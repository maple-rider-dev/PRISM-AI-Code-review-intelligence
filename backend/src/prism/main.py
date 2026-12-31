"""API entry point. Run with: uv run uvicorn prism.main:create_app --factory --reload"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from cryptography.fernet import Fernet
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from prism.analysis.service import AnalysisService
from prism.api import analyses, auth, github, health
from prism.api.dependencies import verify_origin
from prism.api.limits import RateLimiter
from prism.api.middleware import request_context
from prism.auth.service import AuthService
from prism.core.config import Environment, Settings, get_settings
from prism.core.errors import register_error_handlers
from prism.core.logging import configure_logging
from prism.db.session import create_engine, create_session_factory
from prism.github.client import create_http_client
from prism.github.oauth import GitHubOAuth


def create_app(
    settings: Settings | None = None,
    github_transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    """Build the API. Tests pass a transport that stands in for GitHub."""
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)
    http = create_http_client(github_transport)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await http.aclose()
        await engine.dispose()

    is_production = settings.environment is Environment.PRODUCTION
    app = FastAPI(
        title="PRISM API",
        version="0.1.0",
        lifespan=lifespan,
        dependencies=[Depends(verify_origin)],
        docs_url=None if is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if is_production else "/api/openapi.json",
    )
    app.state.settings = settings
    app.state.engine = engine
    app.state.http = http
    app.state.fernet = Fernet(settings.encryption_key.get_secret_value())
    app.state.oauth = GitHubOAuth.from_settings(http, settings)
    sessions = create_session_factory(engine)
    app.state.auth = AuthService(sessions, app.state.oauth, app.state.fernet)
    app.state.analyses = AnalysisService(sessions)

    # The last one added is outermost, so every error response gets an ID and CORS headers.
    app.middleware("http")(RateLimiter())
    app.middleware("http")(request_context)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE"],
        allow_headers=["Content-Type"],
        expose_headers=["X-Request-ID"],
    )
    register_error_handlers(app)
    for module in (health, auth, github, analyses):
        app.include_router(module.router, prefix="/api")
    return app
