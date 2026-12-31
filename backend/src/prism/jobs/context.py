from dataclasses import dataclass

import httpx

from prism.ai.provider import ReviewModel
from prism.auth.service import AuthService
from prism.db.session import SessionFactory


@dataclass(frozen=True)
class WorkerContext:
    """What job handlers need from the worker."""

    sessions: SessionFactory
    auth: AuthService
    http: httpx.AsyncClient
    model: ReviewModel | None  # None when AI review is turned off
