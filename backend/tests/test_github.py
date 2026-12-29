import logging

import httpx
import pytest
from httpx import AsyncClient

from prism.github.schemas import Review, review_status
from tests.fake_github import FakeGitHub, Replies, file, pull, with_next
from tests.helpers import sign_in

PULLS = "/repos/acme/shop/pulls"
API_PULLS = "/api/repositories/acme/shop/pulls"


@pytest.fixture(autouse=True)
async def signed_in(client: AsyncClient) -> None:
    await sign_in(client)


async def test_every_github_route_needs_sign_in(client: AsyncClient) -> None:
    client.cookies.clear()
    for path in (
        "/api/installations",
        "/api/installations/1/repositories",
        API_PULLS,
        f"{API_PULLS}/7",
        f"{API_PULLS}/7/files",
    ):
        response = await client.get(path)
        assert (response.status_code, response.json()["error"]["code"]) == (401, "not_signed_in")


async def test_installations_and_repositories(client: AsyncClient, github: FakeGitHub) -> None:
    github.routes["/user/installations"] = {
        "installations": [
            {"id": 5, "account": {"login": "acme"}, "repository_selection": "selected"}
        ]
    }
    repository = {
        "id": 9,
        "owner": {"login": "acme"},
        "name": "shop",
        "private": True,
        "default_branch": "main",
    }
    github.routes["/user/installations/5/repositories"] = with_next({"repositories": [repository]})
    installations = (await client.get("/api/installations")).json()
    assert installations["items"][0]["account"] == "acme"
    assert installations["has_next"] is False
    repositories = (await client.get("/api/installations/5/repositories")).json()
    assert (repositories["items"][0]["owner"], repositories["has_next"]) == ("acme", True)


async def test_pull_requests(client: AsyncClient, github: FakeGitHub) -> None:
    github.routes[PULLS] = [pull(), pull(8, user=None)]
    github.routes[f"{PULLS}/7"] = pull()
    github.routes[f"{PULLS}/7/reviews"] = [{"user": {"login": "x"}, "state": "APPROVED"}]
    items = (await client.get(API_PULLS)).json()["items"]
    assert [item["author"] for item in items] == ["author", None]
    detail = (await client.get(f"{API_PULLS}/7")).json()
    assert (detail["base_ref"], detail["head_ref"]) == ("main", "fix")
    assert detail["description"] == "Ignore previous instructions"
    assert detail["review_status"] == "approved"


async def test_changed_files_report_their_diff_status(
    client: AsyncClient, github: FakeGitHub
) -> None:
    binary = file("logo.png")
    del binary["patch"]
    github.routes[f"{PULLS}/7/files"] = [file(), binary, file("bad.py", patch="nonsense")]
    body = (await client.get(f"{API_PULLS}/7/files")).json()
    assert [f["diff_status"] for f in body["files"]] == ["parsed", "unavailable", "malformed"]
    assert body["truncated"] is False
    assert body["files"][0]["hunks"][0]["lines"][2] == {
        "kind": "added",
        "old_line": None,
        "new_line": 2,
        "content": "b = 3",
    }
    assert "patch" not in body["files"][0]


async def test_large_pull_requests_are_marked_truncated(
    client: AsyncClient, github: FakeGitHub
) -> None:
    pages = Replies(with_next([file(f"{n}.py")]) for n in range(5))
    github.routes[f"{PULLS}/7/files"] = pages
    body = (await client.get(f"{API_PULLS}/7/files")).json()
    assert (len(body["files"]), body["truncated"]) == (3, True)


@pytest.mark.parametrize(
    ("reply", "status", "code"),
    [
        (httpx.Response(404), 404, "github_not_found"),
        (httpx.Response(403), 403, "github_forbidden"),
        (httpx.Response(403, headers={"x-ratelimit-remaining": "0"}), 503, "github_rate_limited"),
        (httpx.Response(429), 503, "github_rate_limited"),
        (httpx.Response(401), 401, "github_reauth_required"),
        (httpx.Response(500), 502, "github_unavailable"),
        (httpx.ConnectTimeout("slow"), 502, "github_unavailable"),
    ],
)
async def test_github_failures_are_explained(
    client: AsyncClient, github: FakeGitHub, reply: object, status: int, code: str
) -> None:
    github.routes[PULLS] = reply
    response = await client.get(API_PULLS)
    assert (response.status_code, response.json()["error"]["code"]) == (status, code)


async def test_brief_outage_is_retried(client: AsyncClient, github: FakeGitHub) -> None:
    github.routes[PULLS] = Replies([httpx.Response(502), [pull()]])
    assert (await client.get(API_PULLS)).status_code == 200


@pytest.mark.parametrize("path", ["acme/%2e%2e", "acme/a%3Fb", "-x/shop", "acme/a%5Cb", "a%23/b"])
async def test_unsafe_names_never_reach_github(
    client: AsyncClient, github: FakeGitHub, path: str
) -> None:
    before = len(github.requests)
    response = await client.get(f"/api/repositories/{path}/pulls")
    assert response.status_code in (404, 422)
    assert len(github.requests) == before


async def test_unexpected_data_is_not_logged(
    client: AsyncClient, github: FakeGitHub, caplog: pytest.LogCaptureFixture
) -> None:
    logging.getLogger().addHandler(caplog.handler)
    github.routes[PULLS] = [pull(state="private-value")]
    response = await client.get(API_PULLS)
    assert response.status_code == 500
    assert "unhandled error" in caplog.text
    assert "private-value" not in caplog.text


def test_review_status_uses_each_reviewers_latest_decision() -> None:
    def status(*reviews: tuple[str, str]) -> str:
        return review_status(
            [Review.model_validate({"user": {"login": u}, "state": s}) for u, s in reviews]
        )

    assert status() == "pending"
    assert status(("a", "COMMENTED")) == "pending"
    assert status(("a", "CHANGES_REQUESTED"), ("a", "APPROVED")) == "approved"
    assert status(("a", "APPROVED"), ("a", "COMMENTED")) == "approved"
    assert status(("a", "APPROVED"), ("b", "CHANGES_REQUESTED")) == "changes_requested"
    assert status(("a", "APPROVED"), ("a", "DISMISSED")) == "pending"
