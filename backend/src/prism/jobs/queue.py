"""Queue operations on the jobs table. Callers own the transaction."""

import uuid
from datetime import timedelta
from typing import Any

from sqlalchemy import case, func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from prism.jobs.models import Job, JobStatus

ACTIVE = text("status IN ('queued', 'running')")
# A running job whose heartbeat is older than this has lost its worker.
LEASE = timedelta(seconds=60)
# Stops a job that crashes its worker from being retried forever.
MAX_ATTEMPTS = 3
WORKER_LOST = "WorkerLost"


async def enqueue(
    session: AsyncSession, kind: str, payload: dict[str, Any], *, dedupe_key: str | None = None
) -> uuid.UUID | None:
    """Add a job. Returns None if an unfinished job already has the same dedupe_key."""
    statement = (
        insert(Job)
        .values(kind=kind, payload=payload, dedupe_key=dedupe_key)
        .on_conflict_do_nothing(index_elements=["dedupe_key"], index_where=ACTIVE)
        .returning(Job.id)
    )
    return (await session.execute(statement)).scalar_one_or_none()


async def claim_next(session: AsyncSession) -> Job | None:
    """Mark the oldest queued job as running and return it.

    SKIP LOCKED lets several workers claim jobs at once without taking the same one.
    """
    job = (
        await session.execute(
            select(Job)
            .where(Job.status == JobStatus.QUEUED)
            .order_by(Job.created_at)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
    ).scalar_one_or_none()
    if job is not None:
        job.status = JobStatus.RUNNING
        job.attempts += 1
        job.started_at = func.now()
        job.heartbeat_at = func.now()
        await session.flush()
    return job


async def heartbeat(session: AsyncSession, job_id: uuid.UUID, attempt: int) -> bool:
    """Show that the job is still being worked on. Returns False if this claim has been lost."""
    statement = (
        update(Job)
        .where(Job.id == job_id, Job.status == JobStatus.RUNNING, Job.attempts == attempt)
        .values(heartbeat_at=func.now())
        .returning(Job.id)
    )
    return (await session.execute(statement)).scalar_one_or_none() is not None


async def finish(
    session: AsyncSession, job_id: uuid.UUID, attempt: int, *, error: str | None = None
) -> bool:
    """Record the result. Returns False, changing nothing, if this claim has been lost."""
    statement = (
        update(Job)
        .where(Job.id == job_id, Job.status == JobStatus.RUNNING, Job.attempts == attempt)
        .values(
            status=JobStatus.FAILED if error else JobStatus.SUCCEEDED,
            error=error,
            finished_at=func.now(),
        )
        .returning(Job.id)
    )
    return (await session.execute(statement)).scalar_one_or_none() is not None


async def recover_lost(session: AsyncSession) -> list[tuple[uuid.UUID, str]]:
    """Requeue jobs whose worker died, or fail them after MAX_ATTEMPTS.

    Returns the ID and new status of each recovered job.
    """
    exhausted = Job.attempts >= MAX_ATTEMPTS
    lost = (
        select(Job.id)
        .where(Job.status == JobStatus.RUNNING, Job.heartbeat_at < func.now() - LEASE)
        .with_for_update(skip_locked=True)
    )
    statement = (
        update(Job)
        .where(Job.id.in_(lost))
        .values(
            status=case((exhausted, JobStatus.FAILED), else_=JobStatus.QUEUED),
            error=case((exhausted, WORKER_LOST)),
            finished_at=case((exhausted, func.now())),
        )
        .returning(Job.id, Job.status)
        .execution_options(synchronize_session=False)
    )
    return [(job_id, status) for job_id, status in await session.execute(statement)]
