import logging
import time
import uuid
from collections.abc import Awaitable, Callable

from fastapi import Request, Response

from prism.core.errors import unexpected_error

logger = logging.getLogger("prism.request")


async def request_context(
    request: Request, call_next: Callable[[Request], Awaitable[Response]]
) -> Response:
    """Give each request an ID, log it, and turn unexpected exceptions into safe 500s."""
    request.state.request_id = str(uuid.uuid4())
    started = time.perf_counter()
    # The query string is left out because OAuth callbacks carry codes in it.
    context = {
        "request_id": request.state.request_id,
        "method": request.method,
        "path": request.url.path,
    }
    try:
        response = await call_next(request)
    except Exception:
        logger.exception("unhandled error", extra=context)
        response = unexpected_error(request)
    response.headers["X-Request-ID"] = request.state.request_id
    # Answers can contain private code, so browsers and proxies must not keep them.
    response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    duration_ms = round((time.perf_counter() - started) * 1000, 1)
    logger.info(
        "request", extra={**context, "status": response.status_code, "duration_ms": duration_ms}
    )
    return response
