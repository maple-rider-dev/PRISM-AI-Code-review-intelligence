import asyncio
import base64
import hashlib
from datetime import UTC, datetime, timedelta

import pytest
from httpx import AsyncClient
from pydantic import SecretStr
from sqlalchemy import func, select, update

from prism.auth.models import GitHubToken, User, UserSession
from prism.core.config import Settings
from prism.db.session import SessionFactory
from tests.fake_github import FakeGitHub
from tests.helpers import sign_in, start_login

CALLBACK = "/api/auth/github/callback"
APP = "http://localhost:5173/"


async def expire_access_token(sessions: SessionFactory) -> None:
    async with sessions.begin() as db:
        past = datetime.now(UTC) - timedelta(minutes=1)
        await db.execute(update(GitHubToken).values(access_expires_at=past))


async def test_sign_in_and_out(client: AsyncClient) -> None:
    assert (await client.get("/api/auth/me")).status_code == 401
    response = await sign_in(client)
    assert response.headers["location"] == APP
    me = await client.get("/api/auth/me")
    assert me.json() == {"login": "octo", "name": "Octo", "avatar_url": "https://a/1"}

    cookie = client.cookies["prism_session"]
    assert (await client.post("/api/auth/logout")).status_code == 204
    # The old cookie must stop working on the server, not only in this browser.
    client.cookies.set("prism_session", cookie)
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_sign_in_uses_pkce_and_safe_cookies(client: AsyncClient, github: FakeGitHub) -> None:
    query = await start_login(client)
    assert query["redirect_uri"] == APP + "api/auth/github/callback"
    response = await client.get(CALLBACK, params={"code": "c", "state": query["state"]})
    verifier = github.token_requests[0]["code_verifier"]
    digest = hashlib.sha256(verifier.encode()).digest()
    assert query["code_challenge"] == base64.urlsafe_b64encode(digest).rstrip(b"=").decode()
    session = next(
        c for c in response.headers.get_list("set-cookie") if c.startswith("prism_session=")
    )
    assert "HttpOnly" in session
    assert "samesite=lax" in session.lower()


@pytest.mark.parametrize("state", [None, "", "forged", "f\u00f6rged"])
async def test_forged_state_is_rejected(
    client: AsyncClient, github: FakeGitHub, state: str | None
) -> None:
    await start_login(client)
    params = {"code": "c"} | ({"state": state} if state is not None else {})
    response = await client.get(CALLBACK, params=params)
    assert response.headers["location"] == f"{APP}?auth_error=sign_in_expired"
    assert github.token_requests == []


async def test_state_from_another_browser_is_rejected(client: AsyncClient) -> None:
    query = await start_login(client)
    client.cookies.clear()
    response = await client.get(CALLBACK, params={"code": "c", "state": query["state"]})
    assert response.headers["location"].endswith("sign_in_expired")


async def test_cancelled_and_rejected_sign_in(client: AsyncClient, github: FakeGitHub) -> None:
    query = await start_login(client)
    response = await client.get(
        CALLBACK, params={"error": "access_denied", "state": query["state"]}
    )
    assert response.headers["location"].endswith("sign_in_cancelled")
    github.token_error = "bad_verification_code"
    assert (await sign_in(client)).headers["location"].endswith("sign_in_rejected")
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_login_without_github_app(client: AsyncClient, settings: Settings) -> None:
    unconfigured = settings.model_copy(update={"github_client_secret": SecretStr("")})
    client._transport.app.state.settings = unconfigured  # type: ignore[attr-defined]
    response = await client.get("/api/auth/github/login")
    assert response.headers["location"].endswith("github_not_configured")


async def test_stored_credentials_are_not_readable(
    client: AsyncClient, sessions: SessionFactory
) -> None:
    await sign_in(client)
    async with sessions() as db:
        token = (await db.execute(select(GitHubToken))).scalar_one()
        session = (await db.execute(select(UserSession))).scalar_one()
    assert b"ghu_" not in token.access_token
    assert token.refresh_token and b"ghr_" not in token.refresh_token
    assert session.token_hash == hashlib.sha256(client.cookies["prism_session"].encode()).digest()


async def test_signing_in_again_updates_the_same_user(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    github.user["login"] = "renamed"
    await sign_in(client)
    assert (await client.get("/api/auth/me")).json()["login"] == "renamed"
    async with sessions() as db:
        assert (await db.execute(select(func.count()).select_from(User))).scalar_one() == 1


async def test_expired_session_is_rejected(client: AsyncClient, sessions: SessionFactory) -> None:
    await sign_in(client)
    async with sessions.begin() as db:
        await db.execute(update(UserSession).values(expires_at=datetime.now(UTC)))
    assert (await client.get("/api/auth/me")).status_code == 401


async def test_parallel_requests_refresh_the_token_once(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    github.routes["/user/installations"] = {"installations": []}
    await sign_in(client)
    await expire_access_token(sessions)
    responses = await asyncio.gather(*(client.get("/api/installations") for _ in range(4)))
    assert [r.status_code for r in responses] == [200] * 4
    assert [r.get("grant_type") for r in github.token_requests] == [None, "refresh_token"]
    assert github.token_requests[1]["refresh_token"] == "ghr_ghu_1"


async def test_failed_refresh_asks_for_sign_in(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    await expire_access_token(sessions)
    github.token_error = "bad_refresh_token"
    response = await client.get("/api/installations")
    assert response.status_code == 401
    assert response.json()["error"]["code"] == "github_reauth_required"


async def test_delete_account_removes_data_and_revokes_access(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    response = await client.delete("/api/auth/me")
    assert response.json() == {"github_access_revoked": True}
    assert github.valid_tokens == set()
    async with sessions() as db:
        for model in (User, GitHubToken, UserSession):
            assert (await db.execute(select(model))).first() is None


async def test_other_websites_cannot_change_state(client: AsyncClient) -> None:
    await sign_in(client)
    evil = {"Origin": "https://evil.example"}
    assert (await client.post("/api/auth/logout", headers=evil)).status_code == 403
    assert (await client.delete("/api/auth/me", headers=evil)).status_code == 403
    assert (await client.get("/api/auth/me")).status_code == 200
    own = {"Origin": "http://localhost:5173"}
    assert (await client.post("/api/auth/logout", headers=own)).status_code == 204
