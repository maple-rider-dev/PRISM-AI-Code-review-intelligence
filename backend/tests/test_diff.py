import pytest

from prism.github.diff import DiffParseError, parse_patch


def rows(patch: str) -> list[tuple[str, int | None, int | None, str]]:
    return [
        (line.kind, line.old_line, line.new_line, line.content)
        for hunk in parse_patch(patch)
        for line in hunk.lines
    ]


def test_line_numbers_across_hunks() -> None:
    patch = "@@ -1,3 +1,3 @@\n a\n-b\n+B\n c\n@@ -10,2 +10,3 @@ def f():\n x\n+y\n z"
    assert rows(patch) == [
        ("context", 1, 1, "a"),
        ("removed", 2, None, "b"),
        ("added", None, 2, "B"),
        ("context", 3, 3, "c"),
        ("context", 10, 10, "x"),
        ("added", None, 11, "y"),
        ("context", 11, 12, "z"),
    ]
    assert parse_patch(patch)[1].section == "def f():"


def test_new_and_deleted_files() -> None:
    assert rows("@@ -0,0 +1,2 @@\n+a\n+b") == [("added", None, 1, "a"), ("added", None, 2, "b")]
    assert rows("@@ -1 +0,0 @@\n-a") == [("removed", 1, None, "a")]


def test_missing_newline_markers_are_not_lines() -> None:
    marker = "\\ No newline at end of file"
    assert rows(f"@@ -1 +1 @@\n-a\n{marker}\n+b\n{marker}") == [
        ("removed", 1, None, "a"),
        ("added", None, 1, "b"),
    ]


def test_content_that_looks_like_diff_syntax() -> None:
    patch = "@@ -1,2 +1,2 @@\n--- a/x\n+++ b/x\n @@ -9 +9 @@"
    assert [row[3] for row in rows(patch)] == ["-- a/x", "++ b/x", "@@ -9 +9 @@"]


def test_unusual_separators_stay_inside_their_line() -> None:
    assert [r[3] for r in rows("@@ -0,0 +1,2 @@\n+a\x0cb\u2028c\r\n+d")] == ["a\x0cb\u2028c\r", "d"]


def test_blank_context_line_without_its_leading_space() -> None:
    assert rows("@@ -1,2 +1,2 @@\n\n a")[0] == ("context", 1, 1, "")


@pytest.mark.parametrize(
    "patch",
    [
        "not a diff",
        "@@ -1,3 +1,3 @@\n a",
        "@@ -1 +1 @@\n a\n b",
        "@@ -1,1 +1,2 @@\n a\n b",
        "@@ -1 +1 @@\n?a",
    ],
)
def test_inconsistent_patches_are_rejected(patch: str) -> None:
    with pytest.raises(DiffParseError):
        parse_patch(patch)
