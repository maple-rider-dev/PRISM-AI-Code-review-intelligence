"""Start, read and delete a user's analyses."""

import uuid
from datetime import timedelta
from http import HTTPStatus

from sqlalchemy import delete, func, select

from prism.analysis.models import Analysis, Finding
from prism.analysis.pipeline import JOB_KIND
from prism.core.errors import AppError
from prism.db.session import SessionFactory
from prism.github.schemas import PullRequest
from prism.jobs import queue
from prism.jobs.models import Job

PER_PAGE = 30
MAX_STARTS_PER_HOUR = 30


def _not_found() -> AppError:
    return AppError(
        "This analysis does not exist.", code="analysis_not_found", status=HTTPStatus.NOT_FOUND
    )


class AnalysisService:
    def __init__(self, sessions: SessionFactory) -> None:
        self._sessions = sessions

    async def start(
        self, user_id: uuid.UUID, owner: str, repo: str, pull: PullRequest
    ) -> uuid.UUID:
        analysis_id = uuid.uuid4()
        key = f"analysis:{user_id}:"
        async with self._sessions.begin() as session:
            # Counts jobs, which stay when the user deletes an analysis.
            recent = await session.scalar(
                select(func.count())
                .select_from(Job)
                .where(
                    Job.dedupe_key.startswith(key),
                    Job.created_at > func.now() - timedelta(hours=1),
                )
            )
            if (recent or 0) >= MAX_STARTS_PER_HOUR:
                raise AppError(
                    "You have started many analyses this hour. Try again later.",
                    code="too_many_analyses",
                    status=HTTPStatus.TOO_MANY_REQUESTS,
                )
            job_id = await queue.enqueue(
                session,
                JOB_KIND,
                {"analysis_id": str(analysis_id)},
                dedupe_key=f"{key}{pull.repository_id}:{pull.number}",
            )
            if job_id is None:
                raise AppError(
                    "This pull request is already being analysed.",
                    code="analysis_in_progress",
                    status=HTTPStatus.CONFLICT,
                )
            session.add(
                Analysis(
                    id=analysis_id,
                    user_id=user_id,
                    job_id=job_id,
                    repository_id=pull.repository_id,
                    owner=owner,
                    repository=repo,
                    pull_number=pull.number,
                    title=pull.title,
                    base_sha=pull.base_sha,
                    head_sha=pull.head_sha,
                )
            )
        return analysis_id

    async def page(self, user_id: uuid.UUID, page: int) -> tuple[list[tuple[Analysis, Job]], bool]:
        """The user's analyses, newest first, and whether there are more."""
        statement = (
            select(Analysis, Job)
            .join(Job, Job.id == Analysis.job_id)
            .where(Analysis.user_id == user_id)
            .order_by(Analysis.created_at.desc(), Analysis.id)
            .offset((page - 1) * PER_PAGE)
            .limit(PER_PAGE + 1)
        )
        async with self._sessions() as session:
            rows = [(row[0], row[1]) for row in await session.execute(statement)]
        return rows[:PER_PAGE], len(rows) > PER_PAGE

    async def get(
        self, user_id: uuid.UUID, analysis_id: uuid.UUID
    ) -> tuple[Analysis, Job, list[Finding]]:
        async with self._sessions() as session:
            row = (
                await session.execute(
                    select(Analysis, Job)
                    .join(Job, Job.id == Analysis.job_id)
                    .where(Analysis.id == analysis_id, Analysis.user_id == user_id)
                )
            ).one_or_none()
            if row is None:
                raise _not_found()
            findings = await session.scalars(
                select(Finding)
                .where(Finding.analysis_id == analysis_id)
                .order_by(Finding.path, Finding.start_line, Finding.rule, Finding.id)
            )
            return row[0], row[1], list(findings)

    async def delete(self, user_id: uuid.UUID, analysis_id: uuid.UUID) -> None:
        async with self._sessions.begin() as session:
            deleted = await session.execute(
                delete(Analysis)
                .where(Analysis.id == analysis_id, Analysis.user_id == user_id)
                .returning(Analysis.id)
            )
            if deleted.scalar_one_or_none() is None:
                raise _not_found()
