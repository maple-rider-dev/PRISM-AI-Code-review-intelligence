"""Run Ruff on one Python file.

The code goes in through stdin, so nothing from the repository is written to disk, and Ruff ignores
all configuration files and `noqa` comments: the code under review must not decide what is reported.
"""

from pydantic import BaseModel, TypeAdapter, ValidationError
from ruff import find_ruff_bin

from prism.analysis.models import Category, Severity
from prism.analysis.tools import Issue, ToolError, last_line, run

TIMEOUT_SECONDS = 30
SYNTAX_ERROR = "invalid-syntax"

# Likely bugs and security risks only. Style rules are left out.
_SELECT = ("S", "F5", "F6", "F7", "F82", "PLE", "B002", "B006", "B012", "B015", "B018", "B023")
# Too many false alarms to be useful in a review: assert, and any use of subprocess.
_IGNORE = ("S101", "S404", "S603", "S607")

# Ruff does not rate its rules. These ratings are PRISM's own; other rules are medium.
_HIGH = {"S102", "S307", "S501", "S602", "S605", "S608", "F821", SYNTAX_ERROR}
_LOW = {"S110", "S112", "S113", "S311", "B015", "B018"}


class _Position(BaseModel):
    row: int
    column: int


class _Fix(BaseModel):
    message: str | None = None


class _Diagnostic(BaseModel):
    code: str
    name: str
    message: str
    url: str | None = None
    location: _Position
    end_location: _Position
    fix: _Fix | None = None


_DIAGNOSTICS = TypeAdapter(list[_Diagnostic])
_COMMAND = (
    "check",
    "--isolated",
    "--no-cache",
    "--ignore-noqa",
    "--quiet",
    "--output-format=json",
    # The newest version, so that new syntax is not reported as an error.
    "--target-version=py314",
    f"--select={','.join(_SELECT)}",
    f"--ignore={','.join(_IGNORE)}",
    "-",
)


def _severity(code: str) -> Severity:
    if code in _HIGH:
        return Severity.HIGH
    return Severity.LOW if code in _LOW else Severity.MEDIUM


def _issue(item: _Diagnostic) -> Issue:
    start, end = item.location.row, item.end_location.row
    return Issue(
        reporter="ruff",
        rule=item.code,
        category=Category.SECURITY if item.code.startswith("S") else Category.BUG,
        severity=_severity(item.code),
        start_line=start,
        end_line=last_line(start, end, item.end_location.column),
        title=item.message,
        explanation=f"{item.message}\n\nRuff rule: {item.name}. {item.url or ''}".rstrip(),
        suggestion=item.fix.message if item.fix else None,
    )


async def check(code: str, *, is_package_init: bool = False) -> list[Issue]:
    # The real path is untrusted. Ruff only needs to know whether this is an __init__.py, where
    # __all__ may name modules that the file does not import.
    name = "__init__.py" if is_package_init else "file.py"
    status, output = await run(
        [find_ruff_bin(), *_COMMAND, f"--stdin-filename={name}"],
        stdin=code.encode(),
        timeout_seconds=TIMEOUT_SECONDS,
    )
    if status not in (0, 1):  # 1 means it found something
        raise ToolError(f"Ruff exited with status {status}")
    try:
        return [_issue(item) for item in _DIAGNOSTICS.validate_json(output)]
    except ValidationError:
        raise ToolError("Ruff's output has an unexpected form") from None
