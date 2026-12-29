import logging
from http import HTTPStatus
from typing import Literal

from fastapi import APIRouter, Request
from pydantic import BaseModel
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

from prism.core.errors import AppError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/health", tags=["health"])


class Health(BaseModel):
    status: Literal["ok"] = "ok"


@router.get("/live")
async def live() -> Health:
    """The process is running."""
    return Health()


@router.get("/ready")
async def ready(request: Request) -> Health:
    """The process can reach its database."""
    try:
        async with request.app.state.engine.connect() as connection:
            await connection.execute(text("SELECT 1"))
    except (SQLAlchemyError, OSError) as exc:
        logger.warning("readiness check failed", extra={"reason": type(exc).__name__})
        raise AppError(
            "The database is not reachable.",
            code="database_unavailable",
            status=HTTPStatus.SERVICE_UNAVAILABLE,
        ) from exc
    return Health()
