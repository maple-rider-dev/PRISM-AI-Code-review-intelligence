"""The new version of a changed file, checked against its diff."""

from dataclasses import dataclass

from prism.github.schemas import ChangedFile

# File ending -> the language name given to the model.
LANGUAGES = {
    ".py": "Python",
    ".js": "JavaScript",
    ".jsx": "JavaScript",
    ".mjs": "JavaScript",
    ".cjs": "JavaScript",
    ".ts": "TypeScript",
    ".tsx": "TypeScript",
    ".mts": "TypeScript",
    ".cts": "TypeScript",
}


class UnusableFileError(Exception):
    """The file cannot be analysed. `reason` is stored with the analysis."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


@dataclass(frozen=True)
class SourceFile:
    path: str
    language: str
    code: str
    lines: list[str]
    added: frozenset[int]

    def touches_added(self, start: int, end: int) -> bool:
        return not self.added.isdisjoint(range(start, end + 1))


def language_of(path: str) -> str | None:
    name = path.rsplit("/", 1)[-1]
    return LANGUAGES.get(name[name.rfind(".") :].lower()) if "." in name else None


def load(file: ChangedFile, language: str, data: bytes) -> SourceFile:
    try:
        # Every analyser and Git must agree on where lines end, or line numbers would be wrong.
        code = data.decode().replace("\r\n", "\n")
    except UnicodeDecodeError:
        raise UnusableFileError("not_utf8") from None
    if "\0" in code or "\r" in code:
        raise UnusableFileError("unsupported_characters")
    lines = code.split("\n")
    if not _matches_diff(file, lines):
        raise UnusableFileError("content_does_not_match_diff")
    added = frozenset(
        line.new_line
        for hunk in file.hunks
        for line in hunk.lines
        if line.kind == "added" and line.new_line is not None
    )
    return SourceFile(file.path, language, code, lines, added)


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
