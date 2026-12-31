"""Read-only access to the GitHub REST API on behalf of a user."""

import base64
import logging
from http import HTTPStatus
from typing import Any
from urllib.parse import quote

import httpx
from pydantic import BaseModel

from prism.core.errors import AppError
from prism.github.schemas import (
    ChangedFile,
    ChangedFiles,
    FileContent,
    GitHubUser,
    Installation,
    Page,
    PullRequest,
    PullRequestSummary,
    Repository,
    Review,
    review_status,
)

logger = logging.getLogger(__name__)

API_URL = "https://api.github.com"
PER_PAGE = 30
MAX_FILE_PAGES = 3  # of 100 files each
MAX_FILE_BYTES = 500_000
MAX_COMPARED_FILES = 300
_RETRY_STATUSES = {502, 503, 504}


def create_http_client(transport: httpx.AsyncBaseTransport | None = None) -> httpx.AsyncClient:
    return httpx.AsyncClient(
        transport=transport,
        timeout=httpx.Timeout(15, connect=5),
        # Renamed repositories answer with a redirect. httpx drops the token on other hosts.
        follow_redirects=True,
        headers={"User-Agent": "prism-code-review"},
    )


def github_unavailable() -> AppError:
    return AppError(
        "GitHub is not responding. Try again shortly.",
        code="github_unavailable",
        status=HTTPStatus.BAD_GATEWAY,
    )


def reauthentication_required() -> AppError:
    return AppError(
        "Your GitHub connection has expired. Sign in again.",
        code="github_reauth_required",
        status=HTTPStatus.UNAUTHORIZED,
    )


def _error_for(response: httpx.Response) -> AppError:
    status = response.status_code
    if status == 401:
        return reauthentication_required()
    if status == 429 or (
        status == 403
        and (
            response.headers.get("x-ratelimit-remaining") == "0"
            or "retry-after" in response.headers
        )
    ):
        return AppError(
            "GitHub's request limit has been reached. Try again later.",
            code="github_rate_limited",
            status=HTTPStatus.SERVICE_UNAVAILABLE,
        )
    if status == 403:
        return AppError(
            "GitHub does not allow access to this. Check the app's permissions.",
            code="github_forbidden",
            status=HTTPStatus.FORBIDDEN,
        )
    if status == 404:
        return AppError(
            "Not found on GitHub, or PRISM has no access to it.",
            code="github_not_found",
            status=HTTPStatus.NOT_FOUND,
        )
    logger.error("unexpected GitHub response", extra={"github_status": status})
    return github_unavailable()


def _page[T: BaseModel](
    model: type[T], items: list[Any], page: int, response: httpx.Response
) -> Page[T]:
    return Page(
        items=[model.model_validate(item) for item in items],
        page=page,
        has_next="next" in response.links,
    )


class GitHubClient:
    def __init__(self, http: httpx.AsyncClient, token: str | None) -> None:
        self._http = http
        self._headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        if token:
            self._headers["Authorization"] = f"Bearer {token}"

    async def _get(self, path: str, **params: int | str) -> httpx.Response:
        for attempt in (1, 2):
            try:
                response = await self._http.get(
                    f"{API_URL}{path}", params=params, headers=self._headers
                )
            except httpx.TransportError as exc:
                if attempt == 2:
                    raise github_unavailable() from exc
                continue
            if response.status_code in _RETRY_STATUSES and attempt == 1:
                continue
            break
        if response.status_code != 200:
            raise _error_for(response)
        return response

    async def user(self) -> GitHubUser:
        return GitHubUser.model_validate((await self._get("/user")).json())

    async def installations(self, page: int) -> Page[Installation]:
        response = await self._get("/user/installations", page=page, per_page=PER_PAGE)
        return _page(Installation, response.json()["installations"], page, response)

    async def repositories(self, installation_id: int, page: int) -> Page[Repository]:
        response = await self._get(
            f"/user/installations/{installation_id}/repositories", page=page, per_page=PER_PAGE
        )
        return _page(Repository, response.json()["repositories"], page, response)

    async def open_pull_requests(
        self, owner: str, repo: str, page: int
    ) -> Page[PullRequestSummary]:
        response = await self._get(
            f"/repos/{owner}/{repo}/pulls",
            state="open",
            sort="updated",
            direction="desc",
            page=page,
            per_page=PER_PAGE,
        )
        return _page(PullRequestSummary, response.json(), page, response)

    async def pull_request(self, owner: str, repo: str, number: int) -> PullRequest:
        path = f"/repos/{owner}/{repo}/pulls/{number}"
        pull = PullRequest.model_validate((await self._get(path)).json())
        reviews: list[Review] = []
        page = 1
        while True:
            response = await self._get(f"{path}/reviews", page=page, per_page=100)
            reviews += [Review.model_validate(item) for item in response.json()]
            if "next" not in response.links:
                break
            page += 1
        pull.review_status = review_status(reviews)
        return pull

    async def changed_files(self, owner: str, repo: str, number: int) -> ChangedFiles:
        files: list[ChangedFile] = []
        truncated = False
        for page in range(1, MAX_FILE_PAGES + 1):
            response = await self._get(
                f"/repos/{owner}/{repo}/pulls/{number}/files", page=page, per_page=100
            )
            files += [ChangedFile.model_validate(item) for item in response.json()]
            truncated = "next" in response.links
            if not truncated:
                break
        return ChangedFiles(files=files, truncated=truncated)

    async def compared_files(self, owner: str, repo: str, base: str, head: str) -> ChangedFiles:
        """What `head` changes since it branched off `base`, both given as commit IDs."""
        response = await self._get(f"/repos/{owner}/{repo}/compare/{base}...{head}", per_page=1)
        files = [ChangedFile.model_validate(item) for item in response.json().get("files", [])]
        # GitHub lists at most this many files and does not say whether there are more.
        return ChangedFiles(files=files, truncated=len(files) >= MAX_COMPARED_FILES)

    async def head_sha(self, owner: str, repo: str, number: int) -> str:
        """The pull request's newest commit."""
        response = await self._get(f"/repos/{owner}/{repo}/pulls/{number}")
        return PullRequest.model_validate(response.json()).head_sha

    async def file_content(self, owner: str, repo: str, path: str, commit: str) -> bytes | None:
        """A file at a commit, or None if it is larger than PRISM reads."""
        if any(part in ("", ".", "..") for part in path.split("/")):
            raise ValueError("Not a valid path in a repository")
        response = await self._get(f"/repos/{owner}/{repo}/contents/{quote(path)}", ref=commit)
        file = FileContent.model_validate(response.json())
        # GitHub leaves out the content of files over 1 MB and sets another encoding.
        if file.size > MAX_FILE_BYTES or file.encoding != "base64":
            return None
        return base64.b64decode(file.content)
