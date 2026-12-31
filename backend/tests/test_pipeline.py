import asyncio
import sys
from pathlib import Path
from typing import Any

import pytest
from httpx import AsyncClient, MockTransport
from sqlalchemy import text

from prism.analysis import pipeline, ruff, semgrep, tools
from prism.db.session import SessionFactory
from prism.github.client import MAX_FILE_BYTES, GitHubClient, create_http_client
from prism.jobs import worker
from prism.jobs.context import WorkerContext
from tests.fake_github import FakeGitHub, content, file, pull
from tests.fake_model import FakeModel, claim
from tests.helpers import sign_in

PULL = "/repos/acme/shop/pulls/7"
START = "/api/repositories/acme/shop/pulls/7/analyses"
HEAD = "a" * 40


def added(code: str) -> str:
    """The patch of a new file."""
    lines = code.removesuffix("\n").split("\n")
    return "\n".join([f"@@ -0,0 +1,{len(lines)} @@", *(f"+{line}" for line in lines)])


def serve(github: FakeGitHub, files: dict[str, str]) -> None:
    """Make pull request 7 add these files."""
    github.routes[PULL] = pull()
    github.routes[f"{PULL}/reviews"] = []
    github.routes[f"{PULL}/files"] = [
        file(name, status="added", patch=added(code)) for name, code in files.items()
    ]
    for name, code in files.items():
        github.routes[f"/repos/acme/shop/contents/{name}"] = content(code)


async def analyse(github: FakeGitHub, model: FakeModel | None = None) -> pipeline.Result:
    github.valid_tokens.add("t")
    async with create_http_client(MockTransport(github)) as http:
        result = pipeline.Result()
        files = await pipeline.read_files(GitHubClient(http, "t"), "acme", "shop", 7, HEAD, result)
        await pipeline.analyse(files, model or FakeModel(), result)
        return result


async def work(
    client: AsyncClient, sessions: SessionFactory, model: FakeModel | None = None
) -> bool:
    """Run one queued job the way the worker does."""
    state = client._transport.app.state  # type: ignore[attr-defined]
    context = WorkerContext(sessions, state.auth, state.http, model or FakeModel())
    return await worker.run_once(sessions, worker.bind_handlers(context))


async def test_analysis_from_start_to_findings(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    serve(github, {"src/app.py": "x = 1\ny = eval(input())\n", "README.md": "Hello\n"})
    started = await client.post(START)
    assert started.status_code == 202
    url = f"/api/analyses/{started.json()['id']}"
    queued = (await client.get(url)).json()
    assert (queued["status"], queued["findings"], queued["head_sha"]) == ("queued", [], HEAD)

    assert await work(client, sessions)
    done = (await client.get(url)).json()
    assert (done["status"], done["error"]) == ("succeeded", None)
    assert done["finished_at"]
    assert done["skipped"] == [{"path": "README.md", "reason": "unsupported_language"}]
    [finding] = done["findings"]
    assert finding.pop("id")
    assert finding["explanation"].startswith(finding["title"])
    assert {k: finding[k] for k in ("source", "reporter", "rule", "category", "severity")} == {
        "source": "static",
        "reporter": "ruff",
        "rule": "S307",
        "category": "security",
        "severity": "high",
    }
    assert (finding["path"], finding["start_line"], finding["end_line"]) == ("src/app.py", 2, 2)
    assert finding["evidence"] == "y = eval(input())"
    history = (await client.get("/api/analyses")).json()
    assert [(a["title"], a["status"]) for a in history["items"]] == [("Fix totals", "succeeded")]
    assert history["has_next"] is False


async def test_running_the_job_twice_does_not_duplicate_findings(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    serve(github, {"app.py": "eval(x)\n"})
    url = f"/api/analyses/{(await client.post(START)).json()['id']}"
    await work(client, sessions)
    before = (await client.get(url)).json()["findings"]
    async with sessions.begin() as session:
        await session.execute(text("UPDATE jobs SET status = 'queued'"))
    await work(client, sessions)
    after = (await client.get(url)).json()["findings"]
    assert len(before) == len(after) > 0


async def test_one_analysis_at_a_time_per_pull_request(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    serve(github, {"app.py": "x = 1\n"})
    assert (await client.post(START)).status_code == 202
    second = await client.post(START)
    assert (second.status_code, second.json()["error"]["code"]) == (409, "analysis_in_progress")
    await work(client, sessions)
    assert (await client.post(START)).status_code == 202


async def test_analysis_fails_with_a_reason_when_the_pull_request_changes(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    serve(github, {"app.py": "eval(x)\n"})
    url = f"/api/analyses/{(await client.post(START)).json()['id']}"
    github.routes[PULL] = pull(head={"ref": "fix", "sha": "c" * 40})
    await work(client, sessions)
    body = (await client.get(url)).json()
    assert (body["status"], body["error"]) == ("failed", "pull_request_changed")
    assert body["findings"] == []


async def test_analyses_are_private_and_can_be_deleted(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    serve(github, {"app.py": "eval(x)\n"})
    url = f"/api/analyses/{(await client.post(START)).json()['id']}"
    owner_cookies = dict(client.cookies)

    github.user = {**github.user, "id": 2, "login": "other"}
    await sign_in(client)
    assert (await client.get(url)).status_code == 404
    assert (await client.delete(url)).status_code == 404
    assert (await client.get("/api/analyses")).json()["items"] == []

    client.cookies.clear()
    for method, path in (("GET", url), ("DELETE", url), ("GET", "/api/analyses"), ("POST", START)):
        assert (await client.request(method, path)).status_code == 401

    client.cookies.update(owner_cookies)
    assert (await client.delete(url)).status_code == 204
    assert (await client.get(url)).status_code == 404
    # The job is still queued. It finds nothing to do and does not fail.
    requests = len(github.requests)
    assert await work(client, sessions)
    assert len(github.requests) == requests
    async with sessions() as session:
        assert (await session.execute(text("SELECT status FROM jobs"))).scalar_one() == "succeeded"


async def test_only_added_lines_are_reported(github: FakeGitHub) -> None:
    serve(github, {})
    github.routes[f"{PULL}/files"] = [file(patch="@@ -1,2 +1,3 @@\n eval(a)\n+eval(b)\n eval(c)")]
    github.routes["/repos/acme/shop/contents/app.py"] = content("eval(a)\r\neval(b)\r\neval(c)\r\n")
    result = await analyse(github)
    assert {(f.start_line, f.evidence) for f in result.findings} == {(2, "eval(b)")}


async def test_code_under_review_cannot_silence_findings(github: FakeGitHub) -> None:
    code = "# ruff: noqa\n# flake8: noqa\neval(input())  # noqa: S307\n"
    serve(github, {"app.py": code, "ruff.toml": 'exclude = ["*"]\n'})
    assert [f.rule for f in (await analyse(github)).findings] == ["S307"]


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        (content("eval(y)\n"), "content_does_not_match_diff"),
        (content(""), "content_does_not_match_diff"),
        (content(b"\xff\xfe"), "not_utf8"),
        (content("eval(x)\n\0"), "unsupported_characters"),
        (content("eval(x)\ry = 1\n"), "unsupported_characters"),
        (content("eval(x)\n", size=MAX_FILE_BYTES + 1), "too_large"),
        (content("", encoding="none"), "too_large"),
    ],
)
async def test_unusable_files_are_skipped_with_a_reason(
    github: FakeGitHub, reply: dict[str, Any], reason: str
) -> None:
    serve(github, {"app.py": "eval(x)\n"})
    github.routes["/repos/acme/shop/contents/app.py"] = reply
    result = await analyse(github)
    assert (result.findings, result.skipped) == ([], [{"path": "app.py", "reason": reason}])


async def test_files_without_a_usable_diff(github: FakeGitHub) -> None:
    serve(github, {})
    no_diff, renamed, removed = (
        file("big.py"),
        file("new.py", status="renamed", additions=0),
        file("old.py", status="removed", additions=0),
    )
    del no_diff["patch"], renamed["patch"]
    github.routes[f"{PULL}/files"] = [no_diff, renamed, removed, file("bad.py", patch="nonsense")]
    assert (await analyse(github)).skipped == [
        {"path": "big.py", "reason": "no_text_diff"},
        {"path": "bad.py", "reason": "malformed_diff"},
    ]


async def test_syntax_errors_are_reported_and_marked_incomplete(github: FakeGitHub) -> None:
    serve(github, {"app.py": "def f(:\n\n"})
    result = await analyse(github)
    assert [(f.rule, f.severity, f.start_line) for f in result.findings] == [
        ("invalid-syntax", "high", 1)
    ]
    assert {"path": "app.py", "reason": "syntax_error"} in result.skipped


async def test_findings_are_limited_in_number_and_size(github: FakeGitHub) -> None:
    call = "eval(\n" + "    0 +\n" * 30 + "    0)\n"
    serve(github, {"long.py": call, "many.py": "eval(input())\n" * 150, "wide.py": wide_line()})
    result = await analyse(github)
    by_path: dict[str, list[Any]] = {}
    for finding in result.findings:
        by_path.setdefault(finding.path, []).append(finding)
        assert 1 <= len(finding.evidence) <= 2000
    [long] = by_path["long.py"]
    assert (long.start_line, long.end_line) == (1, 10)
    assert long.evidence == "\n".join(call.split("\n")[:10])
    assert len(by_path["many.py"]) == pipeline.MAX_FINDINGS_PER_FILE
    assert result.skipped == [{"path": "many.py", "reason": "too_many_findings"}]
    assert by_path["wide.py"][0].end_line == 1


def wide_line() -> str:
    return f"eval('{'x' * 5000}')\n"


async def test_ruff_problems_do_not_stop_the_analysis(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    serve(github, {"app.py": "eval(x)\n"})
    monkeypatch.setattr(ruff, "_COMMAND", ("check", "--no-such-option"))
    assert (await analyse(github)).skipped == [{"path": "app.py", "reason": "ruff_failed"}]
    monkeypatch.setattr(ruff, "TIMEOUT_SECONDS", 0)
    assert (await analyse(github)).skipped == [{"path": "app.py", "reason": "ruff_failed"}]


async def test_tools_do_not_receive_secrets(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PRISM_ENCRYPTION_KEY", "secret")
    show = "import os; print(sorted(os.environ))"
    status, output = await tools.run([sys.executable, "-c", show], timeout_seconds=20)
    assert status == 0
    assert b"PRISM" not in output


async def test_tools_are_stopped_with_their_children(tmp_path: Path) -> None:
    late = tmp_path / "late"
    child = f"import time; time.sleep(2); open({str(late)!r}, 'w')"
    parent = f"import subprocess, sys; subprocess.run([sys.executable, '-c', {child!r}])"
    with pytest.raises(tools.ToolError):
        await tools.run([sys.executable, "-c", parent], timeout_seconds=1)
    await asyncio.sleep(2)
    assert not late.exists()


@pytest.mark.parametrize("path", ["../secret", "a/../../b", "a//b", "./a"])
async def test_unsafe_file_paths_never_reach_github(github: FakeGitHub, path: str) -> None:
    async with create_http_client(MockTransport(github)) as http:
        with pytest.raises(ValueError, match="valid path"):
            await GitHubClient(http, "t").file_content("acme", "shop", path, HEAD)
    assert github.requests == []


async def test_file_names_are_escaped(github: FakeGitHub) -> None:
    github.valid_tokens.add("t")
    github.routes["/repos/acme/shop/contents/a b?ref=x#.py"] = content("x")
    async with create_http_client(MockTransport(github)) as http:
        assert await GitHubClient(http, "t").file_content("acme", "shop", "a b?ref=x#.py", HEAD)
    assert github.requests[-1].url.params["ref"] == HEAD


async def test_package_init_may_export_its_modules(github: FakeGitHub) -> None:
    code = '__all__ = ["orders"]\n'
    serve(github, {"shop/__init__.py": code, "shop/api.py": code})
    result = await analyse(github)
    assert [(f.path, f.rule) for f in result.findings] == [("shop/api.py", "F822")]


async def test_ruff_and_ai_findings_are_stored_together(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    serve(github, {"app.py": "def f(orders):\n    eval(orders)\n    return orders[0]\n"})
    model = FakeModel(
        claim(3, "return orders[0]"),
        claim(2, "eval(orders)", category="security"),  # Ruff reports this too
        claim(3, "return orders[1]"),
    )
    url = f"/api/analyses/{(await client.post(START)).json()['id']}"
    await work(client, sessions, model)
    body = (await client.get(url)).json()
    assert [(f["source"], f["reporter"], f["start_line"]) for f in body["findings"]] == [
        ("static", "ruff", 2),
        ("ai", "fake-model", 3),
    ]
    assert body["findings"][1]["evidence"] == "    return orders[0]"
    assert body["skipped"] == []


@pytest.mark.parametrize(
    ("model", "path", "reason"),
    [
        (FakeModel(down=True), "", "ai_unavailable"),
        (FakeModel(raw="nonsense"), "app.py", "ai_invalid_answer"),
    ],
)
async def test_ruff_findings_survive_ai_problems(
    github: FakeGitHub, model: FakeModel, path: str, reason: str
) -> None:
    serve(github, {"app.py": "eval(input())\n"})
    result = await analyse(github, model)
    assert [f.rule for f in result.findings] == ["S307"]
    assert result.skipped == [{"path": path, "reason": reason}]


async def test_ai_review_can_be_turned_off(github: FakeGitHub) -> None:
    result = pipeline.Result()
    await pipeline.analyse([], None, result)
    assert result.skipped == [{"path": "", "reason": "ai_disabled"}]


async def test_ai_requests_are_limited(github: FakeGitHub, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(pipeline, "MAX_AI_SECTIONS", 1)
    serve(github, {"a.py": "x = 1\n", "b.py": "y = 1\n"})
    model = FakeModel()
    assert (await analyse(github, model)).skipped == [{"path": "b.py", "reason": "ai_limit"}]
    assert len(model.prompts) == 1


async def test_javascript_and_typescript_get_ai_review_but_not_ruff(github: FakeGitHub) -> None:
    code = "export const total = items.reduce((a, b) => a + b)\n"
    serve(github, {"a.ts": code, "b.TSX": code, "c.mjs": code, "d.d": code, "Makefile": code})
    model = FakeModel(claim(1, code.rstrip("\n")))
    result = await analyse(github, model)
    assert [(f.path, f.source) for f in result.findings] == [
        ("a.ts", "ai"),
        ("b.TSX", "ai"),
        ("c.mjs", "ai"),
    ]
    assert "TypeScript" in model.prompts[0][0]
    assert "JavaScript" in model.prompts[2][0]
    assert [s["path"] for s in result.skipped] == ["d.d", "Makefile"]


@pytest.mark.semgrep
async def test_semgrep_problems_do_not_stop_the_analysis(
    github: FakeGitHub, monkeypatch: pytest.MonkeyPatch
) -> None:
    serve(github, {"app.py": "eval(input())\n"})
    monkeypatch.setattr(semgrep, "_COMMAND", ("scan", "--no-such-option"))
    result = await analyse(github)
    assert [f.rule for f in result.findings] == ["S307"]
    assert result.skipped == [{"path": "", "reason": "semgrep_failed"}]


@pytest.mark.semgrep
async def test_python_and_typescript_in_one_pull_request(
    client: AsyncClient, github: FakeGitHub, sessions: SessionFactory
) -> None:
    await sign_in(client)
    page = "function show(el: Element, name: string) {\n  el.innerHTML = `<b>${name}</b>`\n}\n"
    serve(github, {"app.py": "x = 1\neval(input())\n", "web/page.ts": page})
    url = f"/api/analyses/{(await client.post(START)).json()['id']}"
    await work(client, sessions)
    body = (await client.get(url)).json()
    assert [(f["reporter"], f["path"], f["start_line"], f["rule"]) for f in body["findings"]] == [
        ("ruff", "app.py", 2, "S307"),
        ("semgrep", "web/page.ts", 2, "html-from-variable"),
    ]
    assert body["findings"][1]["evidence"] == "  el.innerHTML = `<b>${name}</b>`"
    assert body["findings"][1]["severity"] == "high"
    assert body["skipped"] == []
