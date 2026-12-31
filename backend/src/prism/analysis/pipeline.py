"""Analyse the lines a pull request adds. Everything read from GitHub is untrusted data."""

import uuid
from collections.abc import Iterator
from dataclasses import dataclass, field
from http import HTTPStatus
from typing import Any

from sqlalchemy import delete

from prism.analysis import ruff
from prism.analysis.models import MAX_EVIDENCE_LENGTH, Analysis, Finding, FindingSource
from prism.core.errors import AppError
from prism.github.client import GitHubClient
from prism.github.schemas import ChangedFile
from prism.jobs.context import WorkerContext

JOB_KIND = "analyse_pull_request"
MAX_EVIDENCE_LINES = 10
MAX_FINDINGS_PER_FILE = 100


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
    result = await analyse(
        github, analysis.owner, analysis.repository, analysis.pull_number, analysis.head_sha
    )

    async with context.sessions.begin() as session:
        stored = await session.get(Analysis, analysis_id, with_for_update=True)
        if stored is None:
            return
        await session.execute(delete(Finding).where(Finding.analysis_id == analysis_id))
        for finding in result.findings:
            finding.analysis_id = analysis_id
        session.add_all(result.findings)
        stored.skipped = result.skipped


async def analyse(
    github: GitHubClient, owner: str, repo: str, number: int, head_sha: str
) -> Result:
    changed = await github.changed_files(owner, repo, number)
    # GitHub lists the files of the newest commit, so make sure that is still the one we want.
    if await github.head_sha(owner, repo, number) != head_sha:
        raise AppError(
            "The pull request changed during the analysis. Start a new one.",
            code="pull_request_changed",
            status=HTTPStatus.CONFLICT,
        )

    result = Result()
    if changed.truncated:
        result.skip("", "too_many_files")
    for file in changed.files:
        if file.status == "removed" or (file.additions == 0 and file.diff_status != "malformed"):
            continue  # adds no lines
        if not file.path.endswith(".py"):
            result.skip(file.path, "unsupported_language")
        elif file.diff_status == "unavailable":
            result.skip(file.path, "no_text_diff")
        elif file.diff_status == "malformed":
            result.skip(file.path, "malformed_diff")
        else:
            data = await github.file_content(owner, repo, file.path, head_sha)
            if data is None:
                result.skip(file.path, "too_large")
            else:
                await _check_file(file, data, result)
    return result


async def _check_file(file: ChangedFile, data: bytes, result: Result) -> None:
    try:
        # Ruff and Git must agree on where lines end, or line numbers would be wrong.
        code = data.decode().replace("\r\n", "\n")
    except UnicodeDecodeError:
        return result.skip(file.path, "not_utf8")
    if "\0" in code or "\r" in code:
        return result.skip(file.path, "unsupported_characters")
    lines = code.split("\n")
    if not _matches_diff(file, lines):
        return result.skip(file.path, "content_does_not_match_diff")

    try:
        diagnostics = await ruff.check(
            code, is_package_init=file.path.rsplit("/", 1)[-1] == "__init__.py"
        )
    except ruff.RuffError:
        return result.skip(file.path, "ruff_failed")
    if any(d.code == ruff.SYNTAX_ERROR for d in diagnostics):
        # Ruff cannot run most rules on such a file, so its result is incomplete.
        result.skip(file.path, "syntax_error")

    added = {line.new_line for hunk in file.hunks for line in hunk.lines if line.kind == "added"}
    findings = list(_findings(file.path, lines, diagnostics, added))
    if len(findings) > MAX_FINDINGS_PER_FILE:
        result.skip(file.path, "too_many_findings")
    result.findings += findings[:MAX_FINDINGS_PER_FILE]


def _matches_diff(file: ChangedFile, lines: list[str]) -> bool:
    """Whether every new line in the diff is at its stated place in the file."""
    return all(
        line.new_line is None
        or (
            0 < line.new_line <= len(lines)
            and lines[line.new_line - 1] == line.content.removesuffix("\r")
        )
        for hunk in file.hunks
        for line in hunk.lines
    )


def _findings(
    path: str, lines: list[str], diagnostics: list[ruff.Diagnostic], added: set[int | None]
) -> Iterator[Finding]:
    """Findings that touch an added line and quote the code they are about."""
    for item in diagnostics:
        start, end = item.lines
        if not added.intersection(range(start, end + 1)):
            continue
        end = min(end, start + MAX_EVIDENCE_LINES - 1)
        evidence = "\n".join(lines[start - 1 : end])[:MAX_EVIDENCE_LENGTH]
        if not evidence.strip():
            continue
        yield Finding(
            source=FindingSource.STATIC,
            reporter="ruff",
            rule=item.code,
            category=item.category,
            severity=item.severity,
            path=path,
            start_line=start,
            # Fewer lines than asked for if the snippet was cut at the length limit.
            end_line=start + evidence.count("\n"),
            evidence=evidence,
            title=item.message[:200],
            explanation=f"{item.message}\n\nRuff rule: {item.name}. {item.url or ''}".rstrip(),
            suggestion=item.fix.message if item.fix else None,
        )
