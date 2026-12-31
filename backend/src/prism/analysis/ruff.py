"""Run Ruff on one Python file.

The code goes in through stdin, so nothing from the repository is written to disk, and Ruff ignores
all configuration files and `noqa` comments: the code under review must not decide what is reported.
"""

import asyncio
import os

from pydantic import BaseModel, ConfigDict, TypeAdapter
from ruff import find_ruff_bin

from prism.analysis.models import Category, Severity

TIMEOUT_SECONDS = 30
SYNTAX_ERROR = "invalid-syntax"

# Likely bugs and security risks only. Style rules are left out.
_SELECT = ("S", "F5", "F6", "F7", "F82", "PLE", "B002", "B006", "B012", "B015", "B018", "B023")
# Too many false alarms to be useful in a review: assert, and any use of subprocess.
_IGNORE = ("S101", "S404", "S603", "S607")

# Ruff does not rate its rules. These ratings are PRISM's own; other rules are medium.
_HIGH = {"S102", "S307", "S501", "S602", "S605", "S608", "F821", SYNTAX_ERROR}
_LOW = {"S110", "S112", "S113", "S311", "B015", "B018"}


class RuffError(Exception):
    """Ruff did not produce a usable result. Carries no output, which may quote the code."""


class _Position(BaseModel):
    row: int
    column: int


class _Fix(BaseModel):
    message: str | None = None


class Diagnostic(BaseModel):
    model_config = ConfigDict(hide_input_in_errors=True)

    code: str
    name: str
    message: str
    url: str | None = None
    location: _Position
    end_location: _Position
    fix: _Fix | None = None

    @property
    def lines(self) -> tuple[int, int]:
        start, end = self.location.row, self.end_location.row
        # A range that ends before the first character of a line does not include that line.
        if end > start and self.end_location.column == 1:
            end -= 1
        return start, end

    @property
    def category(self) -> Category:
        return Category.SECURITY if self.code.startswith("S") else Category.BUG

    @property
    def severity(self) -> Severity:
        if self.code in _HIGH:
            return Severity.HIGH
        return Severity.LOW if self.code in _LOW else Severity.MEDIUM


_DIAGNOSTICS: TypeAdapter[list[Diagnostic]] = TypeAdapter(list[Diagnostic])
_COMMAND: tuple[str, ...] = (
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


def _environment() -> dict[str, str]:
    """Only what Windows needs to start a program. PRISM's secrets are not passed on."""
    return {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}


async def check(code: str, *, is_package_init: bool = False) -> list[Diagnostic]:
    # The real path is untrusted. Ruff only needs to know whether this is an __init__.py, where
    # __all__ may name modules that the file does not import.
    name = "__init__.py" if is_package_init else "file.py"
    process = await asyncio.create_subprocess_exec(
        find_ruff_bin(),
        *_COMMAND,
        f"--stdin-filename={name}",
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        env=_environment(),
    )
    try:
        async with asyncio.timeout(TIMEOUT_SECONDS):
            output, _ = await process.communicate(code.encode())
    except TimeoutError:
        raise RuffError("Ruff took too long") from None
    finally:
        if process.returncode is None:
            process.kill()
            await process.wait()
    if process.returncode not in (0, 1):  # 1 means it found something
        raise RuffError(f"Ruff exited with status {process.returncode}")
    return _DIAGNOSTICS.validate_json(output)
