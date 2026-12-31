"""Run Semgrep with PRISM's own rules on all files of an analysis at once.

Semgrep needs files on disk. They get neutral names in a temporary folder that is deleted right
after the run, so nothing from the repository can act as configuration.
"""

import os
import shutil
import sysconfig
import tempfile
from collections.abc import Sequence
from dataclasses import dataclass, field
from pathlib import Path

from pydantic import BaseModel, ValidationError

from prism.analysis.models import Category, Severity
from prism.analysis.source import SourceFile
from prism.analysis.tools import Issue, ToolError, last_line, run

RULES = Path(__file__).with_name("semgrep_rules.yml")
TIMEOUT_SECONDS = 180
_ENDINGS = {"Python": ".py", "JavaScript": ".jsx", "TypeScript": ".ts"}
_COMMAND = (
    "scan",
    "--json",
    "--quiet",
    "--metrics=off",
    "--disable-version-check",
    "--disable-nosem",  # comments in the code under review must not hide findings
    "--no-git-ignore",
    "--timeout=10",  # seconds per file and rule
    "--jobs=2",
)


class _Position(BaseModel):
    line: int
    col: int


class _Metadata(BaseModel):
    title: str
    category: Category
    severity: Severity
    suggestion: str


class _Extra(BaseModel):
    message: str
    metadata: _Metadata


class _Match(BaseModel):
    check_id: str
    path: str
    start: _Position
    end: _Position
    extra: _Extra


class _Problem(BaseModel):
    path: str | None = None


class _Output(BaseModel):
    results: list[_Match]
    errors: list[_Problem]


@dataclass
class Report:
    issues: dict[str, list[Issue]] = field(default_factory=dict)
    # Files that Semgrep could not read completely.
    incomplete: set[str] = field(default_factory=set)


def _issue(match: _Match) -> Issue:
    data = match.extra.metadata
    return Issue(
        reporter="semgrep",
        rule=match.check_id.rsplit(".", 1)[-1],  # Semgrep adds the rule file's folder in front
        category=data.category,
        severity=data.severity,
        start_line=match.start.line,
        end_line=last_line(match.start.line, match.end.line, match.end.col),
        title=data.title,
        explanation=" ".join(match.extra.message.split()),
        suggestion=data.suggestion,
    )


# Where Python's own programs are, including Semgrep. On Linux, Semgrep also starts `uname`.
_PROGRAMS = sysconfig.get_path("scripts")


def _program() -> str:
    path = shutil.which("semgrep", path=_PROGRAMS)
    if path is None:
        raise ToolError("Semgrep is not installed")
    return path


async def check(files: Sequence[SourceFile]) -> Report:
    report = Report()
    if not files:
        return report
    with tempfile.TemporaryDirectory(prefix="prism-", ignore_cleanup_errors=True) as name:
        folder = Path(name)
        code = folder / "code"
        code.mkdir()
        paths: dict[str, str] = {}
        for number, file in enumerate(files):
            ending = ".tsx" if file.path.lower().endswith(".tsx") else _ENDINGS[file.language]
            target = f"f{number}{ending}"
            (code / target).write_text(file.code, encoding="utf-8", newline="\n")
            paths[target] = file.path
        status, output = await run(
            [_program(), *_COMMAND, f"--config={RULES}", "code"],
            folder=folder,
            timeout_seconds=TIMEOUT_SECONDS,
            environment={
                "PATH": _PROGRAMS if os.name == "nt" else f"{_PROGRAMS}:/usr/bin:/bin",
                "PYTHONUTF8": "1",
                "HOME": name,
                "USERPROFILE": name,
                "TMPDIR": name,
                "TEMP": name,
                "TMP": name,
                "SEMGREP_SETTINGS_FILE": str(folder / "settings.yml"),
            },
        )
    if status != 0:
        raise ToolError(f"Semgrep exited with status {status}")
    try:
        result = _Output.model_validate_json(output)
        for match in result.results:
            report.issues.setdefault(paths[_name(match.path)], []).append(_issue(match))
        for problem in result.errors:
            if problem.path is None:
                raise ToolError("Semgrep reported a general error")
            report.incomplete.add(paths[_name(problem.path)])
    except (ValidationError, KeyError):
        raise ToolError("Semgrep's output has an unexpected form") from None
    return report


def _name(path: str) -> str:
    return path.replace("\\", "/").rsplit("/", 1)[-1]
