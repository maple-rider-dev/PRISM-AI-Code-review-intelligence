from typing import Annotated

from fastapi import APIRouter, Path, Query

from prism.api.dependencies import GitHub
from prism.github.schemas import (
    ChangedFiles,
    Installation,
    Page,
    PullRequest,
    PullRequestSummary,
    Repository,
)

router = APIRouter(tags=["github"])

# These go into GitHub URLs, so only characters valid in GitHub names are accepted.
Owner = Annotated[str, Path(pattern=r"^[A-Za-z0-9][A-Za-z0-9_-]{0,99}$")]
Repo = Annotated[str, Path(pattern=r"^(\.{0,2}[A-Za-z0-9_-][A-Za-z0-9._-]{0,99}|\.{3,100})$")]
Number = Annotated[int, Path(ge=1, le=2**31)]
PageNumber = Annotated[int, Query(ge=1, le=1000)]


@router.get("/installations")
async def list_installations(github: GitHub, page: PageNumber = 1) -> Page[Installation]:
    """Accounts where the user can use the PRISM GitHub App."""
    return await github.installations(page)


@router.get("/installations/{installation_id}/repositories")
async def list_repositories(
    github: GitHub, installation_id: Annotated[int, Path(ge=1)], page: PageNumber = 1
) -> Page[Repository]:
    """Repositories in an installation that the user can access."""
    return await github.repositories(installation_id, page)


@router.get("/repositories/{owner}/{repo}/pulls")
async def list_pull_requests(
    github: GitHub, owner: Owner, repo: Repo, page: PageNumber = 1
) -> Page[PullRequestSummary]:
    """Open pull requests, most recently updated first."""
    return await github.open_pull_requests(owner, repo, page)


@router.get("/repositories/{owner}/{repo}/pulls/{number}")
async def get_pull_request(github: GitHub, owner: Owner, repo: Repo, number: Number) -> PullRequest:
    return await github.pull_request(owner, repo, number)


@router.get("/repositories/{owner}/{repo}/pulls/{number}/files")
async def list_changed_files(
    github: GitHub, owner: Owner, repo: Repo, number: Number
) -> ChangedFiles:
    """Changed files with parsed diffs, up to 300 files."""
    return await github.changed_files(owner, repo, number)
