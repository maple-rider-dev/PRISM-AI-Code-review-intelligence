import uuid
from datetime import datetime
from http import HTTPStatus
from typing import Annotated, Literal, cast

from fastapi import APIRouter, Depends, Request, Response
from pydantic import BaseModel, ConfigDict

from prism.analysis.models import Analysis, Category, Finding, FindingSource, Severity
from prism.analysis.service import AnalysisService
from prism.api.dependencies import CurrentUser, GitHub
from prism.api.github import Number, Owner, PageNumber, Repo
from prism.core.errors import AppError
from prism.github.schemas import ChangedFiles, Page
from prism.jobs.models import Job, JobStatus
from prism.reports import markdown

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
    return _detail(*await analyses.get(user.id, analysis_id))


@router.get("/analyses/{analysis_id}/files")
async def get_analysed_files(
    user: CurrentUser, github: GitHub, analyses: Analyses, analysis_id: uuid.UUID
) -> ChangedFiles:
    """The diff between the analysed commits, read live from GitHub."""
    analysis, _, _ = await analyses.get(user.id, analysis_id)
    return await github.compared_files(
        analysis.owner, analysis.repository, analysis.base_sha, analysis.head_sha
    )


@router.get("/analyses/{analysis_id}/export", response_class=Response)
async def export_analysis(
    user: CurrentUser,
    analyses: Analyses,
    analysis_id: uuid.UUID,
    format: Literal["json", "markdown"] = "json",
) -> Response:
    """The finished analysis as a file."""
    analysis, job, findings = await analyses.get(user.id, analysis_id)
    if job.status != JobStatus.SUCCEEDED:
        raise AppError(
            "Only a finished analysis can be exported.",
            code="analysis_not_finished",
            status=HTTPStatus.CONFLICT,
        )
    if format == "json":
        content = _detail(analysis, job, findings).model_dump_json(indent=2)
        media_type, ending = "application/json", "json"
    else:
        content = markdown.render(analysis, findings)
        media_type, ending = "text/markdown", "md"
    # The names are limited to letters, digits, "-", "_" and "." by the Repo pattern.
    name = f"prism-{analysis.repository}-{analysis.pull_number}.{ending}"
    return Response(
        content,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{name}"'},
    )


def _detail(analysis: Analysis, job: Job, findings: list[Finding]) -> AnalysisDetail:
    return AnalysisDetail(
        **_summary(analysis, job).model_dump(),
        findings=[FindingOut.model_validate(finding) for finding in findings],
        skipped=[Skipped.model_validate(item) for item in analysis.skipped],
    )


@router.delete("/analyses/{analysis_id}", status_code=HTTPStatus.NO_CONTENT)
async def delete_analysis(user: CurrentUser, analyses: Analyses, analysis_id: uuid.UUID) -> None:
    await analyses.delete(user.id, analysis_id)
