"""Data read from GitHub. Aliases say where each value sits in GitHub's JSON."""

from datetime import datetime
from typing import Literal, Self

from pydantic import AliasPath, BaseModel, ConfigDict, Field, model_validator

from prism.github.diff import DiffParseError, Hunk, parse_patch


class GitHubData(BaseModel):
    # Validation errors reach the logs, so they must not quote repository content.
    model_config = ConfigDict(hide_input_in_errors=True)


class Page[T](BaseModel):
    items: list[T]
    page: int
    has_next: bool


class GitHubUser(GitHubData):
    id: int
    login: str
    name: str | None = None
    avatar_url: str | None = None


class Installation(GitHubData):
    """An account on which the user has installed the PRISM GitHub App."""

    id: int
    account: str | None = Field(None, validation_alias=AliasPath("account", "login"))
    repository_selection: Literal["all", "selected"]


class Repository(GitHubData):
    id: int
    owner: str = Field(validation_alias=AliasPath("owner", "login"))
    name: str
    private: bool
    description: str | None = None
    language: str | None = None
    default_branch: str
    pushed_at: datetime | None = None


class PullRequestSummary(GitHubData):
    number: int
    title: str
    state: Literal["open", "closed"]
    draft: bool = False
    # Missing when the author's account was deleted.
    author: str | None = Field(None, validation_alias=AliasPath("user", "login"))
    base_ref: str = Field(validation_alias=AliasPath("base", "ref"))
    head_ref: str = Field(validation_alias=AliasPath("head", "ref"))
    head_sha: str = Field(validation_alias=AliasPath("head", "sha"))
    created_at: datetime
    updated_at: datetime


ReviewStatus = Literal["approved", "changes_requested", "pending"]


class PullRequest(PullRequestSummary):
    description: str | None = Field(None, validation_alias="body")
    repository_id: int = Field(validation_alias=AliasPath("base", "repo", "id"))
    base_sha: str = Field(validation_alias=AliasPath("base", "sha"))
    merged: bool
    commits: int
    additions: int
    deletions: int
    changed_files: int
    review_status: ReviewStatus = "pending"


class Review(GitHubData):
    author: str | None = Field(None, validation_alias=AliasPath("user", "login"))
    state: str


class ChangedFile(GitHubData):
    path: str = Field(validation_alias="filename")
    previous_path: str | None = Field(None, validation_alias="previous_filename")
    status: str
    additions: int
    deletions: int
    # Read from GitHub but not returned by our API, which returns the parsed hunks.
    patch: str | None = Field(None, exclude=True)
    # unavailable: GitHub sent no text diff (binary, too large, or only renamed).
    diff_status: Literal["parsed", "unavailable", "malformed"] = "unavailable"
    hunks: list[Hunk] = []

    @model_validator(mode="after")
    def _parse(self) -> Self:
        if self.patch is not None:
            try:
                self.hunks = parse_patch(self.patch)
                self.diff_status = "parsed"
            except DiffParseError:
                self.diff_status = "malformed"
        return self


class FileContent(GitHubData):
    size: int
    encoding: str
    content: str


class ChangedFiles(GitHubData):
    files: list[ChangedFile]
    # True when the pull request has more files than PRISM reads.
    truncated: bool


def review_status(reviews: list[Review]) -> ReviewStatus:
    """Combine reviews the way GitHub does: each reviewer's latest decision counts."""
    latest: dict[str | None, str] = {}
    for review in reviews:
        if review.state in ("APPROVED", "CHANGES_REQUESTED", "DISMISSED"):
            latest[review.author] = review.state
    if "CHANGES_REQUESTED" in latest.values():
        return "changes_requested"
    return "approved" if "APPROVED" in latest.values() else "pending"
