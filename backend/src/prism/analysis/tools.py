"""Run analysers as separate programs, and the form in which they report problems."""

import asyncio
import os
import signal
import subprocess
import sys
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from prism.analysis.models import Category, Severity

if sys.platform == "win32":
    _NO_WINDOW = subprocess.CREATE_NO_WINDOW
else:
    _NO_WINDOW = 0


class ToolError(Exception):
    """An analyser gave no usable result. Carries no output, which may quote the code."""


@dataclass(frozen=True)
class Issue:
    """A problem reported by an analyser. Lines count from 1 and include the last one."""

    reporter: str
    rule: str
    category: Category
    severity: Severity
    start_line: int
    end_line: int
    title: str
    explanation: str
    suggestion: str | None = None


def last_line(start: int, end: int, end_column: int) -> int:
    """A range that ends before the first character of a line does not include that line."""
    return end - 1 if end > start and end_column == 1 else end


async def _stop(process: asyncio.subprocess.Process) -> None:
    """Stop the program together with the programs it started."""
    if process.returncode is not None:
        return
    if sys.platform == "win32":
        killer = await asyncio.create_subprocess_exec(
            Path(os.environ["SYSTEMROOT"], "System32", "taskkill.exe"),
            *("/T", "/F", "/PID", str(process.pid)),
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
        )
        await killer.wait()
    else:
        os.killpg(process.pid, signal.SIGKILL)
    await process.wait()


async def run(
    command: Sequence[str],
    *,
    timeout_seconds: float,
    stdin: bytes = b"",
    folder: Path | None = None,
    environment: Mapping[str, str] | None = None,
) -> tuple[int, bytes]:
    """Run a program and return its exit status and output.

    It gets only the given environment, so PRISM's secrets are not passed on.
    """
    # Windows needs this one to start most programs.
    base = {name: os.environ[name] for name in ("SYSTEMROOT",) if name in os.environ}
    process = await asyncio.create_subprocess_exec(
        *command,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.DEVNULL,
        cwd=folder,
        env=base | dict(environment or {}),
        start_new_session=True,  # so that _stop can reach child processes on Linux
        creationflags=_NO_WINDOW,
    )
    try:
        async with asyncio.timeout(timeout_seconds):
            output, _ = await process.communicate(stdin)
    except TimeoutError:
        raise ToolError("The program took too long") from None
    finally:
        await _stop(process)
    assert process.returncode is not None  # noqa: S101 - narrows the type for mypy
    return process.returncode, output
