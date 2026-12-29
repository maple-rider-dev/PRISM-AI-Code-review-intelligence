"""Parse the hunks of a unified diff, as returned in GitHub's `patch` field.

Line numbers come only from hunk headers and are checked against the header's counts, so a caller
can rely on them. Input is untrusted: anything inconsistent raises DiffParseError.
"""

import re
from typing import Literal

from pydantic import BaseModel

_HUNK_HEADER = re.compile(r"^@@ -(\d+)(?:,(\d+))? \+(\d+)(?:,(\d+))? @@ ?(.*)$", re.DOTALL)
_KINDS: dict[str, Literal["context", "added", "removed"]] = {
    " ": "context",
    "+": "added",
    "-": "removed",
}


class DiffParseError(ValueError):
    pass


class DiffLine(BaseModel):
    kind: Literal["context", "added", "removed"]
    old_line: int | None
    new_line: int | None
    content: str


class Hunk(BaseModel):
    old_start: int
    old_count: int
    new_start: int
    new_count: int
    section: str
    lines: list[DiffLine]


def parse_patch(patch: str) -> list[Hunk]:
    # Not splitlines(): it also splits on characters such as form feed that can occur in source.
    rows = patch.split("\n")
    if rows[-1] == "":
        rows.pop()

    hunks: list[Hunk] = []
    index = 0
    while index < len(rows):
        header = _HUNK_HEADER.match(rows[index])
        if header is None:
            raise DiffParseError(f"Expected a hunk header at patch line {index + 1}")
        old_start, old_count, new_start, new_count = (
            int(value) if value is not None else 1 for value in header.groups()[:4]
        )
        index += 1

        lines: list[DiffLine] = []
        old, new = old_start, new_start
        old_end, new_end = old_start + old_count, new_start + new_count
        while old < old_end or new < new_end:
            if index >= len(rows):
                raise DiffParseError("The patch ends in the middle of a hunk")
            row = rows[index]
            index += 1
            if row.startswith("\\"):  # "\ No newline at end of file"
                continue
            kind = _KINDS.get(row[:1] or " ")
            if kind is None:
                raise DiffParseError(f"Unexpected prefix at patch line {index}")
            in_old, in_new = kind != "added", kind != "removed"
            lines.append(
                DiffLine(
                    kind=kind,
                    old_line=old if in_old else None,
                    new_line=new if in_new else None,
                    content=row[1:],
                )
            )
            old += in_old
            new += in_new
            if old > old_end or new > new_end:
                raise DiffParseError("A hunk has more lines than its header says")
        while index < len(rows) and rows[index].startswith("\\"):
            index += 1

        hunks.append(
            Hunk(
                old_start=old_start,
                old_count=old_count,
                new_start=new_start,
                new_count=new_count,
                section=header.group(5),
                lines=lines,
            )
        )
    return hunks
