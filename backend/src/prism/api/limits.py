"""Limit how many requests one address can send. Counts are kept in memory, per API process."""

import time
from collections.abc import Awaitable, Callable
from http import HTTPStatus

from fastapi import Request, Response

from prism.core.errors import error_response

WINDOW_SECONDS = 60
# Path prefix -> requests per window. The first match applies.
LIMITS = (("/api/health", None), ("/api/auth/github", 20), ("/api", 300))
MAX_TRACKED = 10_000


class RateLimiter:
    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._window = 0
        self._counts: dict[tuple[str, str], int] = {}

    def allow(self, address: str, path: str) -> bool:
        prefix, limit = next(
            ((prefix, limit) for prefix, limit in LIMITS if path.startswith(prefix)), ("", None)
        )
        if limit is None:
            return True
        window = int(self._clock() // WINDOW_SECONDS)
        if window != self._window or len(self._counts) >= MAX_TRACKED:
            self._window = window
            self._counts.clear()
        key = (address, prefix)
        self._counts[key] = self._counts.get(key, 0) + 1
        return self._counts[key] <= limit

    async def __call__(
        self, request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        address = request.client.host if request.client else ""
        if self.allow(address, request.url.path):
            return await call_next(request)
        response = error_response(
            request,
            HTTPStatus.TOO_MANY_REQUESTS,
            "too_many_requests",
            "Too many requests. Wait a minute and try again.",
        )
        response.headers["Retry-After"] = str(WINDOW_SECONDS)
        return response
