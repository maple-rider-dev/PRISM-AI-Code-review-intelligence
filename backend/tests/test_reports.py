import re
from datetime import UTC, datetime
from pathlib import Path

from httpx import AsyncClient

from prism.analysis.models import Analysis, Finding
from prism.db.session import SessionFactory
from prism.reports import markdown
from tests.fake_github import FakeGitHub, file
from tests.fake_model import FakeModel, claim
from tests.helpers import sign_in
from tests.test_pipeline import HEAD, START, serve, work

SOURCE = Path(markdown.__file__).parents[1]


async def test_export(client: AsyncClient, github: FakeGitHub, sessions: SessionFactory) -> None:
    await sign_in(client)
    serve(github, {"app.py": "x = eval(input())\ny = x[0]\n", "a.md": "hi\n"})
    url = f"/api/analyses/{(await client.post(START)).json()['id']}"
    early = await client.get(f"{url}/export")
    assert (early.status_code, early.json()["error"]["code"]) == (409, "analysis_not_finished")
    await work(client, sessions, FakeModel(claim(2, "y = x[0]")))

    as_json = await client.get(f"{url}/export", params={"format": "json"})
    assert as_json.headers["content-disposition"] == 'attachment; filename="prism-shop-7.json"'
    assert as_json.json() == (await client.get(url)).json()

    response = await client.get(f"{url}/export", params={"format": "markdown"})
    assert response.headers["content-type"].startswith("text/markdown")
    text = response.text
    assert text.index("## Static analysis") < text.index("## AI hypotheses (1)")
    assert "```\ny = x[0]\n```" in text
    assert "- a\\.md: the language is not supported" in text
    assert (await client.get(f"{url}/export", params={"format": "pdf"})).status_code == 422


async def test_analysed_files_use_the_analysed_commits(
    client: AsyncClient, github: FakeGitHub
) -> None:
    await sign_in(client)
    serve(github, {"app.py": "x = 1\n"})
    url = f"/api/analyses/{(await client.post(START)).json()['id']}/files"
    github.routes[f"/repos/acme/shop/compare/{'b' * 40}...{HEAD}"] = {"files": [file()]}
    body = (await client.get(url)).json()
    assert ([f["path"] for f in body["files"]], body["truncated"]) == (["app.py"], False)
    github.user = {**github.user, "id": 2}
    await sign_in(client)
    assert (await client.get(url)).status_code == 404


def test_untrusted_text_cannot_change_the_report() -> None:
    evil = "x](http://evil) <img src=x> @someone\n# Heading ``` **b**"
    analysis = Analysis(
        owner="acme",
        repository="shop",
        pull_number=7,
        title=evil,
        head_sha=HEAD,
        created_at=datetime(2026, 12, 31, tzinfo=UTC),
        skipped=[{"path": evil, "reason": evil}],
    )
    finding = Finding(
        source="ai",
        reporter="m",
        category="bug",
        severity="low",
        path=evil,
        start_line=1,
        end_line=2,
        evidence="````\n# not a heading\n",
        title=evil,
        explanation=evil,
        suggestion=evil,
    )
    text = markdown.render(analysis, [finding])
    prose = text.replace("`````\n````\n# not a heading\n\n`````", "")
    assert prose != text
    assert not re.search(r"(?<!\\)[<`]|(?<!\\)\]\(|@s|^# Heading", prose, re.MULTILINE)


def test_every_skip_reason_has_an_explanation() -> None:
    code = "\n".join(path.read_text(encoding="utf-8") for path in SOURCE.glob("analysis/*.py"))
    used = set(re.findall(r'(?:\.skip\([\w."]*, |UnusableFileError\()"(\w+)"', code))
    assert len(used) >= 12
    assert used == set(markdown.REASONS)
