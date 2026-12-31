"""Background worker. Run with: uv run python -m prism.jobs.worker"""

import asyncio
import contextlib
import logging
import traceback
import uuid
from collections.abc import Awaitable, Callable, Mapping
from functools import partial
from typing import Any

import httpx
from cryptography.fernet import Fernet
from sqlalchemy.exc import SQLAlchemyError

from prism.ai.ollama import OllamaModel
from prism.ai.provider import ReviewModel
from prism.analysis import pipeline
from prism.auth.service import AuthService
from prism.core.config import Settings, get_settings
from prism.core.errors import AppError
from prism.core.logging import configure_logging
from prism.db.session import SessionFactory, create_engine, create_session_factory
from prism.github.client import create_http_client
from prism.github.oauth import GitHubOAuth
from prism.jobs import queue
from prism.jobs.context import WorkerContext

logger = logging.getLogger(__name__)

# A handler may run again after a crash, so repeating it must be safe. It must not block the event
# loop: a blocked loop sends no heartbeats, and another worker would then take the job.
JobHandler = Callable[[dict[str, Any]], Awaitable[None]]

# Several heartbeats fit in one lease, so a brief database outage does not lose the job.
HEARTBEAT_SECONDS = queue.LEASE.total_seconds() / 4

# Job kinds and the functions that run them.
HANDLERS: dict[str, Callable[[WorkerContext, dict[str, Any]], Awaitable[None]]] = {
    pipeline.JOB_KIND: pipeline.run,
}


def bind_handlers(context: WorkerContext) -> dict[str, JobHandler]:
    return {kind: partial(handler, context) for kind, handler in HANDLERS.items()}


class ClaimLostError(Exception):
    """Another worker may have taken over the job, so this one must stop."""


async def _send_heartbeats(
    sessions: SessionFactory, job_id: uuid.UUID, attempt: int, seconds: float
) -> None:
    """Keep the claim alive. Returns only when it has been lost."""
    while True:
        await asyncio.sleep(seconds)
        try:
            async with sessions.begin() as session:
                if not await queue.heartbeat(session, job_id, attempt):
                    return
        except (SQLAlchemyError, OSError):
            logger.warning("heartbeat failed, will retry", extra={"job_id": str(job_id)})


async def _run_while_claimed(work: Awaitable[None], heartbeats: Awaitable[None]) -> None:
    """Wait for the work, but cancel it with ClaimLostError if the heartbeats end first."""
    working, beating = asyncio.ensure_future(work), asyncio.ensure_future(heartbeats)
    try:
        await asyncio.wait({working, beating}, return_when=asyncio.FIRST_COMPLETED)
        if not working.done():
            beating.result()
            raise ClaimLostError
        working.result()
    finally:
        working.cancel()
        beating.cancel()
        await asyncio.gather(working, beating, return_exceptions=True)


async def recover_lost_jobs(sessions: SessionFactory) -> None:
    async with sessions.begin() as session:
        recovered = await queue.recover_lost(session)
    for job_id, status in recovered:
        logger.warning("job lost its worker", extra={"job_id": str(job_id), "status": status})


async def run_once(
    sessions: SessionFactory,
    handlers: Mapping[str, JobHandler],
    heartbeat_seconds: float = HEARTBEAT_SECONDS,
) -> bool:
    """Run one job if any is queued. Returns whether a job was found."""
    await recover_lost_jobs(sessions)
    async with sessions.begin() as session:
        job = await queue.claim_next(session)
        if job is None:
            return False
        job_id, kind, payload, attempt = job.id, job.kind, job.payload, job.attempts

    context = {"job_id": str(job_id), "kind": kind, "attempt": attempt}
    logger.info("job started", extra=context)
    error: str | None = None
    handler = handlers.get(kind)
    if handler is None:
        error = f"No handler for job kind '{kind}'"
        logger.error("job has no handler", extra=context)
    else:
        try:
            await _run_while_claimed(
                handler(payload), _send_heartbeats(sessions, job_id, attempt, heartbeat_seconds)
            )
        except ClaimLostError:
            logger.warning("job stopped, claim lost", extra=context)
            return True
        except AppError as exc:  # an expected failure, whose code can be shown to the user
            error = exc.code
            logger.warning("job failed", extra=context | {"error": error})
        except Exception as exc:
            # Keep only the type: messages may contain private repository content.
            error = type(exc).__name__
            stack = "".join(traceback.format_tb(exc.__traceback__))
            logger.error("job failed", extra=context | {"error": error, "stack": stack})

    async with sessions.begin() as session:
        recorded = await queue.finish(session, job_id, attempt, error=error)
    if not recorded:
        logger.warning("job result discarded, claim lost", extra=context)
    elif error is None:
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


def create_model(http: httpx.AsyncClient, settings: Settings) -> ReviewModel | None:
    if settings.ai_provider == "none":
        return None
    return OllamaModel(
        http, str(settings.ollama_url), settings.ollama_model, think=settings.ollama_think
    )


async def main() -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    http = create_http_client()
    sessions = create_session_factory(engine)
    fernet = Fernet(settings.encryption_key.get_secret_value())
    auth = AuthService(sessions, GitHubOAuth.from_settings(http, settings), fernet)
    handlers = bind_handlers(WorkerContext(sessions, auth, http, create_model(http, settings)))
    logger.info("worker started", extra={"kinds": sorted(HANDLERS)})
    try:
        await run_forever(sessions, handlers, settings.worker_poll_seconds)
    finally:
        await http.aclose()
        await engine.dispose()
        logger.info("worker stopped")


if __name__ == "__main__":
    with contextlib.suppress(KeyboardInterrupt):
        asyncio.run(main())
