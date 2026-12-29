"""API entry point. Run with: uv run uvicorn prism.main:create_app --factory --reload"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

import httpx
from cryptography.fernet import Fernet
from fastapi import Depends, FastAPI
from fastapi.middleware.cors import CORSMiddleware

from prism.api import auth, github, health
from prism.api.dependencies import verify_origin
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
    app.state.oauth = GitHubOAuth(
        http,
        settings.github_client_id,
        settings.github_client_secret,
        redirect_uri=f"{settings.public_origin}/api/auth/github/callback",
    )
    app.state.auth = AuthService(create_session_factory(engine), app.state.oauth, app.state.fernet)

    # Added first so that CORS wraps it and error responses keep their CORS headers.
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
    for module in (health, auth, github):
        app.include_router(module.router, prefix="/api")
    return app
