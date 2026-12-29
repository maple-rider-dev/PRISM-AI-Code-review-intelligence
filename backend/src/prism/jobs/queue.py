"""Queue operations on the jobs table. Callers own the transaction."""

import uuid
from typing import Any

from sqlalchemy import func, select, text, update
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from prism.jobs.models import Job, JobStatus

ACTIVE = text("status IN ('queued', 'running')")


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
        job.started_at = func.now()
        await session.flush()
    return job


async def finish(session: AsyncSession, job_id: uuid.UUID, *, error: str | None = None) -> None:
    await session.execute(
        update(Job)
        .where(Job.id == job_id, Job.status == JobStatus.RUNNING)
        .values(
            status=JobStatus.FAILED if error else JobStatus.SUCCEEDED,
            error=error,
            finished_at=func.now(),
        )
    )
