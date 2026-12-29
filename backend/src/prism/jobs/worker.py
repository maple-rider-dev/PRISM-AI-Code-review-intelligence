"""Background worker. Run with: uv run python -m prism.jobs.worker"""

import asyncio
import contextlib
import logging
from collections.abc import Awaitable, Callable, Mapping
from typing import Any

from sqlalchemy.exc import SQLAlchemyError

from prism.core.config import get_settings
from prism.core.logging import configure_logging
from prism.db.session import SessionFactory, create_engine, create_session_factory
from prism.jobs import queue

logger = logging.getLogger(__name__)

JobHandler = Callable[[dict[str, Any]], Awaitable[None]]

# Job kinds and the functions that run them. The analysis pipeline registers here in M3.
HANDLERS: dict[str, JobHandler] = {}


async def run_once(sessions: SessionFactory, handlers: Mapping[str, JobHandler]) -> bool:
    """Run one job if any is queued. Returns whether a job was found."""
    async with sessions.begin() as session:
        job = await queue.claim_next(session)
        if job is None:
            return False
        job_id, kind, payload = job.id, job.kind, job.payload

    context = {"job_id": str(job_id), "kind": kind}
    logger.info("job started", extra=context)
    error: str | None = None
    handler = handlers.get(kind)
    if handler is None:
        error = f"No handler for job kind '{kind}'"
        logger.error("job has no handler", extra=context)
    else:
        try:
            await handler(payload)
        except Exception as exc:
            # Store only the type: messages may contain private repository content.
            error = type(exc).__name__
            logger.exception("job failed", extra=context)

    async with sessions.begin() as session:
        await queue.finish(session, job_id, error=error)
    if error is None:
        logger.info("job succeeded", extra=context)
    return True


async def run_forever(
    sessions: SessionFactory, handlers: Mapping[str, JobHandler], poll_seconds: float
) -> None:
    while True:
        try:
            found = await run_once(sessions, handlers)
        except (SQLAlchemyError, OSError):
            logger.exception("database unavailable, will retry")
            found = False
        if not found:
            await asyncio.sleep(poll_seconds)


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    logger.info("worker started", extra={"kinds": sorted(HANDLERS)})
    try:
        await run_forever(create_session_factory(engine), HANDLERS, settings.worker_poll_seconds)
    finally:
        await engine.dispose()
        logger.info("worker stopped")


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
