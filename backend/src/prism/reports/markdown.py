"""An analysis as Markdown. Text from repositories and models is untrusted, so it is escaped."""

import re

from prism.analysis.models import Analysis, Finding, FindingSource

REASONS = {
    "ai_disabled": "AI review is turned off on this server",
    "ai_invalid_answer": "the AI model gave an unusable answer for part of this file",
    "ai_limit": "the AI review limit was reached",
    "ai_unavailable": "the AI model was not available, so AI review is missing or incomplete",
    "content_does_not_match_diff": "the file does not match its diff",
    "malformed_diff": "GitHub's diff could not be read",
    "no_text_diff": "GitHub gave no text diff",
    "not_utf8": "the file is not UTF-8 text",
    "ruff_failed": "Ruff could not check this file",
    "semgrep_failed": "Semgrep could not run, so some checks are missing",
    "semgrep_incomplete": "Semgrep could not read all of this file",
    "syntax_error": "syntax errors stopped some checks",
    "too_large": "the file is too large",
    "too_many_files": "the pull request has more files than PRISM reads",
    "too_many_findings": "only the first findings are listed",
    "unsupported_characters": "the file has unsupported characters",
    "unsupported_language": "the language is not supported",
}

_SPECIAL = re.compile(r"([\\`*_{}\[\]()#+\-.!|<>~&:$])")


def _text(value: str) -> str:
    """One paragraph of plain text that cannot create links, HTML, headings or mentions."""
    escaped = _SPECIAL.sub(r"\\\1", " ".join(value.split()))
    return escaped.replace("@", "@\u200b")  # an invisible space, so nobody is notified


def _code(value: str) -> str:
    """A code block whose fence is longer than any run of backticks inside it."""
    longest = max((len(run) for run in re.findall(r"`+", value)), default=0)
    fence = "`" * max(3, longest + 1)
    return f"{fence}\n{value}\n{fence}"


def _finding(finding: Finding) -> str:
    lines = f"line {finding.start_line}"
    if finding.end_line != finding.start_line:
        lines = f"lines {finding.start_line} to {finding.end_line}"
    reporter = " ".join(part for part in (finding.reporter, finding.rule) if part)
    parts = [
        f"### {_text(finding.title)}",
        f"{finding.severity.capitalize()} {finding.category} in {_text(finding.path)}, {lines}. "
        f"Reported by {_text(reporter)}.",
        _code(finding.evidence),
        _text(finding.explanation),
    ]
    if finding.suggestion:
        parts.append(f"Suggested fix: {_text(finding.suggestion)}")
    return "\n\n".join(parts)


def render(analysis: Analysis, findings: list[Finding]) -> str:
    repository = _text(f"{analysis.owner}/{analysis.repository}")
    parts = [
        f"# PRISM report: {repository}, pull request {analysis.pull_number}",
        _text(analysis.title),
        f"Commit {analysis.head_sha}, analysed on {analysis.created_at:%Y-%m-%d}.",
        "PRISM does not find every problem, and only added lines are checked.",
    ]
    for source, heading, note in (
        (FindingSource.STATIC, "Static analysis", "Found by fixed rules."),
        (
            FindingSource.AI,
            "AI hypotheses",
            "Suggested by a language model. They can be wrong, so check each one.",
        ),
    ):
        group = [finding for finding in findings if finding.source == source]
        parts += [f"## {heading} ({len(group)})", note if group else "No findings."]
        parts += [_finding(finding) for finding in group]
    if analysis.skipped:
        rows = [
            f"- {_text(item['path']) or 'Whole pull request'}: "
            f"{REASONS.get(item['reason'], _text(item['reason']))}"
            for item in analysis.skipped
        ]
        parts += ["## Not fully analysed", "\n".join(rows)]
    return "\n\n".join(parts) + "\n"
