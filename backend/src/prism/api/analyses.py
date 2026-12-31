import uuid
from datetime import datetime
from http import HTTPStatus
from typing import Annotated, cast

from fastapi import APIRouter, Depends, Request
from pydantic import BaseModel, ConfigDict

from prism.analysis.models import Analysis, Category, FindingSource, Severity
from prism.analysis.service import AnalysisService
from prism.api.dependencies import CurrentUser, GitHub
from prism.api.github import Number, Owner, PageNumber, Repo
from prism.github.schemas import Page
from prism.jobs.models import Job, JobStatus

router = APIRouter(tags=["analyses"])


def get_analyses(request: Request) -> AnalysisService:
    return cast(AnalysisService, request.app.state.analyses)


Analyses = Annotated[AnalysisService, Depends(get_analyses)]


class AnalysisSummary(BaseModel):
    id: uuid.UUID
    owner: str
    repository: str
    pull_number: int
    title: str
    base_sha: str
    head_sha: str
    status: JobStatus
    # A short code such as "pull_request_changed" when the analysis failed.
    error: str | None
    created_at: datetime
    finished_at: datetime | None


class FindingOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    source: FindingSource
    reporter: str
    rule: str | None
    category: Category
    severity: Severity
    path: str
    start_line: int
    end_line: int
    evidence: str
    title: str
    explanation: str
    suggestion: str | None


class Skipped(BaseModel):
    path: str  # empty when it concerns the whole pull request
    reason: str


class AnalysisDetail(AnalysisSummary):
    findings: list[FindingOut]
    skipped: list[Skipped]


class Started(BaseModel):
    id: uuid.UUID


def _summary(analysis: Analysis, job: Job) -> AnalysisSummary:
    return AnalysisSummary(
        id=analysis.id,
        owner=analysis.owner,
        repository=analysis.repository,
        pull_number=analysis.pull_number,
        title=analysis.title,
        base_sha=analysis.base_sha,
        head_sha=analysis.head_sha,
        status=JobStatus(job.status),
        error=job.error,
        created_at=analysis.created_at,
        finished_at=job.finished_at,
    )


@router.post(
    "/repositories/{owner}/{repo}/pulls/{number}/analyses", status_code=HTTPStatus.ACCEPTED
)
async def start_analysis(
    github: GitHub, user: CurrentUser, analyses: Analyses, owner: Owner, repo: Repo, number: Number
) -> Started:
    """Queue an analysis of the pull request's newest commit."""
    pull = await github.pull_request(owner, repo, number)
    return Started(id=await analyses.start(user.id, owner, repo, pull))


@router.get("/analyses")
async def list_analyses(
    user: CurrentUser, analyses: Analyses, page: PageNumber = 1
) -> Page[AnalysisSummary]:
    """The user's analyses, newest first."""
    rows, has_next = await analyses.page(user.id, page)
    return Page(items=[_summary(*row) for row in rows], page=page, has_next=has_next)


@router.get("/analyses/{analysis_id}")
async def get_analysis(
    user: CurrentUser, analyses: Analyses, analysis_id: uuid.UUID
) -> AnalysisDetail:
    analysis, job, findings = await analyses.get(user.id, analysis_id)
    return AnalysisDetail(
        **_summary(analysis, job).model_dump(),
        findings=[FindingOut.model_validate(finding) for finding in findings],
        skipped=[Skipped.model_validate(item) for item in analysis.skipped],
    )


@router.delete("/analyses/{analysis_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_analysis(user: CurrentUser, analyses: Analyses, analysis_id: uuid.UUID) -> None:
    await analyses.delete(user.id, analysis_id)
