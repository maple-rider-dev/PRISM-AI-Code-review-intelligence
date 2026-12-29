from typing import Any

from sqlalchemy import select

from prism.db.session import SessionFactory
from prism.jobs import queue
from prism.jobs.models import Job, JobStatus
from prism.jobs.worker import run_once


async def add(sessions: SessionFactory, kind: str = "demo", key: str | None = None) -> Any:
    async with sessions.begin() as session:
        return await queue.enqueue(session, kind, {"n": 1}, dedupe_key=key)


async def only_job(sessions: SessionFactory) -> Job:
    async with sessions() as session:
        return (await session.execute(select(Job))).scalar_one()


async def test_worker_runs_job(sessions: SessionFactory) -> None:
    seen: list[dict[str, Any]] = []

    async def handler(payload: dict[str, Any]) -> None:
        seen.append(payload)

    await add(sessions)
    assert await run_once(sessions, {"demo": handler}) is True
    assert await run_once(sessions, {"demo": handler}) is False
    assert seen == [{"n": 1}]
    job = await only_job(sessions)
    assert job.status == JobStatus.SUCCEEDED
    assert job.started_at and job.finished_at


async def test_failed_job_stores_only_the_error_type(sessions: SessionFactory) -> None:
    async def handler(_: dict[str, Any]) -> None:
        raise ValueError("private code")

    await add(sessions)
    await run_once(sessions, {"demo": handler})
    job = await only_job(sessions)
    assert (job.status, job.error) == (JobStatus.FAILED, "ValueError")


async def test_unknown_kind_fails(sessions: SessionFactory) -> None:
    await add(sessions, kind="mystery")
    await run_once(sessions, {})
    assert (await only_job(sessions)).status == JobStatus.FAILED


async def test_duplicate_is_rejected_until_first_finishes(sessions: SessionFactory) -> None:
    async def handler(_: dict[str, Any]) -> None:
        return None

    assert await add(sessions, key="pr-1") is not None
    assert await add(sessions, key="pr-1") is None
    assert await add(sessions, key="pr-2") is not None
    while await run_once(sessions, {"demo": handler}):
        pass
    assert await add(sessions, key="pr-1") is not None


async def test_two_workers_never_claim_the_same_job(sessions: SessionFactory) -> None:
    first_id = await add(sessions)
    second_id = await add(sessions)
    async with sessions.begin() as one, sessions.begin() as two, sessions.begin() as three:
        first = await queue.claim_next(one)
        second = await queue.claim_next(two)
        assert first and second
        assert {first.id, second.id} == {first_id, second_id}
        assert await queue.claim_next(three) is None
