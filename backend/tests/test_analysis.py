from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError

from prism.analysis.models import MAX_EVIDENCE_LENGTH, Analysis, Finding
from prism.auth.models import User
from prism.db.session import SessionFactory
from prism.jobs import queue
from tests.helpers import sign_in


async def add_finding(sessions: SessionFactory, **changes: Any) -> None:
    """Store an analysis with one finding for the signed-in user."""
    async with sessions.begin() as session:
        user_id = (await session.execute(select(User.id))).scalar_one()
        job_id = await queue.enqueue(session, "demo", {})
        assert job_id
        analysis = Analysis(
            user_id=user_id,
            job_id=job_id,
            repository_id=9,
            owner="acme",
            repository="shop",
            pull_number=7,
            title="Fix totals",
            base_sha="b" * 40,
            head_sha="a" * 40,
        )
        session.add(analysis)
        await session.flush()
        values: dict[str, Any] = {
            "source": "static",
            "reporter": "ruff",
            "rule": "S105",
            "category": "security",
            "severity": "medium",
            "path": "app.py",
            "start_line": 2,
            "end_line": 3,
            "evidence": "b = 3",
            "title": "Hardcoded password",
            "explanation": "A password is written in the code.",
        }
        session.add(Finding(analysis_id=analysis.id, **values | changes))


async def count(sessions: SessionFactory, model: type[Analysis] | type[Finding]) -> int:
    async with sessions() as session:
        return (await session.execute(select(func.count()).select_from(model))).scalar_one()


async def test_deleting_the_account_deletes_its_analyses(
    client: AsyncClient, sessions: SessionFactory
) -> None:
    await sign_in(client)
    await add_finding(sessions)
    assert (await count(sessions, Analysis), await count(sessions, Finding)) == (1, 1)
    assert (await client.delete("/api/auth/me")).is_success
    assert (await count(sessions, Analysis), await count(sessions, Finding)) == (0, 0)


@pytest.mark.parametrize(
    ("changes", "constraint"),
    [
        ({"source": "guess"}, "ck_findings_source"),
        ({"category": "style"}, "ck_findings_category"),
        ({"severity": "huge"}, "ck_findings_severity"),
        ({"start_line": 0}, "ck_findings_lines"),
        ({"start_line": 4}, "ck_findings_lines"),
        ({"evidence": ""}, "ck_findings_evidence"),
        ({"evidence": "x" * (MAX_EVIDENCE_LENGTH + 1)}, "ck_findings_evidence"),
    ],
)
async def test_database_rejects_invalid_findings(
    client: AsyncClient, sessions: SessionFactory, changes: dict[str, Any], constraint: str
) -> None:
    await sign_in(client)
    with pytest.raises(IntegrityError, match=constraint):
        await add_finding(sessions, **changes)
    assert await count(sessions, Analysis) == 0
