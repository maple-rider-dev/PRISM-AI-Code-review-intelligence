import asyncio
import logging
from datetime import timedelta
from typing import Any

import pytest
from sqlalchemy import func, select, update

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


async def test_failed_job_reveals_only_the_error_type(
    sessions: SessionFactory, caplog: pytest.LogCaptureFixture
) -> None:
    async def handler(_: dict[str, Any]) -> None:
        message = "private " + "code"  # joined here because the stack shows source lines
        raise ValueError(message)

    await add(sessions)
    with caplog.at_level(logging.INFO):
        await run_once(sessions, {"demo": handler})
    job = await only_job(sessions)
    assert (job.status, job.error) == (JobStatus.FAILED, "ValueError")
    record = next(r for r in caplog.records if r.message == "job failed")
    assert "in handler" in vars(record)["stack"]
    assert not any("private code" in str(vars(r)) for r in caplog.records)
    assert "private code" not in caplog.text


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


async def claim(sessions: SessionFactory) -> Job:
    async with sessions.begin() as session:
        job = await queue.claim_next(session)
    assert job
    return job


async def age_heartbeat(sessions: SessionFactory, age: timedelta) -> None:
    async with sessions.begin() as session:
        await session.execute(update(Job).values(heartbeat_at=func.now() - age))


async def recover(sessions: SessionFactory) -> list[str]:
    async with sessions.begin() as session:
        return [status for _, status in await queue.recover_lost(session)]


EXPIRED = queue.LEASE + timedelta(seconds=5)


async def test_job_of_a_dead_worker_is_run_again(sessions: SessionFactory) -> None:
    runs: list[dict[str, Any]] = []

    async def handler(payload: dict[str, Any]) -> None:
        runs.append(payload)

    await add(sessions, key="pr-1")
    await claim(sessions)  # and the worker dies here
    assert await run_once(sessions, {"demo": handler}) is False
    await age_heartbeat(sessions, EXPIRED)
    assert await run_once(sessions, {"demo": handler}) is True
    job = await only_job(sessions)
    assert (job.status, job.attempts, len(runs)) == (JobStatus.SUCCEEDED, 2, 1)


async def test_recent_heartbeat_prevents_recovery(sessions: SessionFactory) -> None:
    await add(sessions)
    job = await claim(sessions)
    await age_heartbeat(sessions, EXPIRED)
    async with sessions.begin() as session:
        assert await queue.heartbeat(session, job.id, job.attempts)
    assert await recover(sessions) == []


async def test_job_that_keeps_losing_its_worker_fails(sessions: SessionFactory) -> None:
    await add(sessions, key="pr-1")
    outcomes = []
    for _ in range(queue.MAX_ATTEMPTS):
        await claim(sessions)
        await age_heartbeat(sessions, EXPIRED)
        outcomes += await recover(sessions)
    assert outcomes == [JobStatus.QUEUED, JobStatus.QUEUED, JobStatus.FAILED]
    job = await only_job(sessions)
    assert (job.error, job.finished_at is not None) == (queue.WORKER_LOST, True)
    assert await add(sessions, key="pr-1") is not None


async def test_old_claim_cannot_change_a_reclaimed_job(sessions: SessionFactory) -> None:
    await add(sessions)
    old = await claim(sessions)
    await age_heartbeat(sessions, EXPIRED)
    await recover(sessions)
    new = await claim(sessions)
    async with sessions.begin() as session:
        assert not await queue.heartbeat(session, old.id, old.attempts)
        assert not await queue.finish(session, old.id, old.attempts)
    assert (await only_job(sessions)).status == JobStatus.RUNNING
    async with sessions.begin() as session:
        assert await queue.finish(session, new.id, new.attempts)


async def test_heartbeats_are_sent_while_a_job_runs(sessions: SessionFactory) -> None:
    async def handler(_: dict[str, Any]) -> None:
        await age_heartbeat(sessions, EXPIRED)
        async with asyncio.timeout(5):
            while (await only_job(sessions)).heartbeat_at < before:  # noqa: ASYNC110
                await asyncio.sleep(0.01)

    await add(sessions)
    async with sessions() as session:
        before = (await session.execute(select(func.now()))).scalar_one()
    await run_once(sessions, {"demo": handler}, heartbeat_seconds=0.01)
    assert (await only_job(sessions)).status == JobStatus.SUCCEEDED


async def test_handler_is_cancelled_when_its_claim_is_lost(sessions: SessionFactory) -> None:
    cancelled = False

    async def handler(_: dict[str, Any]) -> None:
        nonlocal cancelled
        await age_heartbeat(sessions, EXPIRED)
        async with sessions.begin() as session:
            await session.execute(update(Job).values(status=JobStatus.QUEUED))
        try:
            await asyncio.sleep(30)
        except asyncio.CancelledError:
            cancelled = True
            raise

    await add(sessions)
    async with asyncio.timeout(5):
        await run_once(sessions, {"demo": handler}, heartbeat_seconds=0.01)
    assert cancelled
    assert (await only_job(sessions)).status == JobStatus.QUEUED
