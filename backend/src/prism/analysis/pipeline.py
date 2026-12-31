"""Analyse the lines a pull request adds. Everything read from GitHub is untrusted data."""

import logging
import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any

from sqlalchemy import delete

from prism.ai import review
from prism.ai.provider import ModelUnavailableError, ReviewModel
from prism.analysis import ruff, semgrep
from prism.analysis.models import (
    MAX_EVIDENCE_LENGTH,
    MAX_EVIDENCE_LINES,
    Analysis,
    Finding,
    FindingSource,
)
from prism.analysis.source import SourceFile, UnusableFileError, language_of, load
from prism.analysis.tools import Issue, ToolError
from prism.core.errors import AppError
from prism.github.client import GitHubClient
from prism.jobs.context import WorkerContext

logger = logging.getLogger(__name__)

JOB_KIND = "analyse_pull_request"
MAX_FINDINGS_PER_FILE = 100
# Each section is one request to the model and takes seconds.
MAX_AI_SECTIONS = 40


@dataclass
class Result:
    findings: list[Finding] = field(default_factory=list)
    skipped: list[dict[str, str]] = field(default_factory=list)

    def skip(self, path: str, reason: str) -> None:
        self.skipped.append({"path": path, "reason": reason})


async def run(context: WorkerContext, payload: dict[str, Any]) -> None:
    """Job handler. Running it again replaces the earlier result."""
    analysis_id = uuid.UUID(payload["analysis_id"])
    async with context.sessions() as session:
        analysis = await session.get(Analysis, analysis_id)
    if analysis is None:  # deleted by the user while the job was waiting
        return

    github = GitHubClient(context.http, await context.auth.access_token(analysis.user_id))
    result = Result()
    files = await read_files(
        github,
        analysis.owner,
        analysis.repository,
        analysis.pull_number,
        analysis.head_sha,
        result,
    )
    await analyse(files, context.model, result)

    async with context.sessions.begin() as session:
        stored = await session.get(Analysis, analysis_id, with_for_update=True)
        if stored is None:
            return
        await session.execute(delete(Finding).where(Finding.analysis_id == analysis_id))
        for finding in result.findings:
            finding.analysis_id = analysis_id
        session.add_all(result.findings)
        stored.skipped = result.skipped


async def read_files(
    github: GitHubClient, owner: str, repo: str, number: int, head_sha: str, result: Result
) -> list[SourceFile]:
    """The changed files that can be analysed. The others are recorded as skipped."""
    changed = await github.changed_files(owner, repo, number)
    # GitHub lists the files of the newest commit, so make sure that is still the one we want.
    if await github.head_sha(owner, repo, number) != head_sha:
        raise AppError(
            "The pull request changed during the analysis. Start a new one.",
            code="pull_request_changed",
            status=HTTPStatus.CONFLICT,
        )

    if changed.truncated:
        result.skip("", "too_many_files")
    files: list[SourceFile] = []
    for file in changed.files:
        only_moved = file.status == "renamed" and file.additions == 0
        only_removes = file.diff_status == "parsed" and file.additions == 0
        if file.status == "removed" or only_moved or only_removes:
            continue  # adds no lines
        language = language_of(file.path)
        if language is None:
            result.skip(file.path, "unsupported_language")
        elif file.diff_status == "unavailable":
            result.skip(file.path, "no_text_diff")
        elif file.diff_status == "malformed":
            result.skip(file.path, "malformed_diff")
        else:
            data = await github.file_content(owner, repo, file.path, head_sha)
            if data is None:
                result.skip(file.path, "too_large")
                continue
            try:
                files.append(load(file, language, data))
            except UnusableFileError as exc:
                result.skip(file.path, exc.reason)
    return files


async def analyse(files: list[SourceFile], model: ReviewModel | None, result: Result) -> None:
    for file in files:
        if file.language == "Python":
            await _run_ruff(file, result)
    await _run_semgrep(files, result)
    if model is None:
        result.skip("", "ai_disabled")
    else:
        await _run_model(files, model, result)


async def _run_ruff(file: SourceFile, result: Result) -> None:
    is_init = file.path.rsplit("/", 1)[-1] == "__init__.py"
    try:
        issues = await ruff.check(file.code, is_package_init=is_init)
    except ToolError:
        return result.skip(file.path, "ruff_failed")
    if any(issue.rule == ruff.SYNTAX_ERROR for issue in issues):
        # Ruff cannot run most rules on such a file, so its result is incomplete.
        result.skip(file.path, "syntax_error")
    _add_issues(file, issues, result)


async def _run_semgrep(files: list[SourceFile], result: Result) -> None:
    try:
        report = await semgrep.check(files)
    except ToolError:
        return result.skip("", "semgrep_failed")
    for file in files:
        if file.path in report.incomplete:
            result.skip(file.path, "semgrep_incomplete")
        _add_issues(file, report.issues.get(file.path, []), result)


def _add_issues(file: SourceFile, issues: list[Issue], result: Result) -> None:
    findings = list(_findings(file, issues))
    if len(findings) > MAX_FINDINGS_PER_FILE:
        result.skip(file.path, "too_many_findings")
    result.findings += findings[:MAX_FINDINGS_PER_FILE]


def _findings(file: SourceFile, issues: list[Issue]) -> Iterator[Finding]:
    """Findings that touch an added line and quote the code they are about."""
    for issue in issues:
        start = issue.start_line
        if not file.touches_added(start, issue.end_line):
            continue
        end = min(issue.end_line, start + MAX_EVIDENCE_LINES - 1)
        evidence = "\n".join(file.lines[start - 1 : end])[:MAX_EVIDENCE_LENGTH]
        if not evidence.strip():
            continue
        yield Finding(
            source=FindingSource.STATIC,
            reporter=issue.reporter,
            rule=issue.rule,
            category=issue.category,
            severity=issue.severity,
            path=file.path,
            start_line=start,
            # Fewer lines than asked for if the snippet was cut at the length limit.
            end_line=start + evidence.count("\n"),
            evidence=evidence,
            title=issue.title[:200],
            explanation=issue.explanation,
            suggestion=issue.suggestion,
        )


async def _run_model(files: list[SourceFile], model: ReviewModel, result: Result) -> None:
    found: list[Finding] = []
    asked = dropped = 0
    try:
        for file in files:
            for section in review.sections(file):
                if asked == MAX_AI_SECTIONS:
                    result.skip(file.path, "ai_limit")
                    break
                asked += 1
                answer = await review.review_section(model, file, section)
                found += answer.findings
                dropped += answer.dropped
                if answer.invalid_answer:
                    result.skip(file.path, "ai_invalid_answer")
    except ModelUnavailableError:
        result.skip("", "ai_unavailable")
    kept = review.without_duplicates(found, result.findings)
    result.findings += kept
    logger.info(
        "AI review done",
        extra={"model": model.name, "sections": asked, "kept": len(kept), "dropped": dropped},
    )
