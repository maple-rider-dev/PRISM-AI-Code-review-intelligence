"""API entry point. Run with: uv run uvicorn prism.main:create_app --factory --reload"""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from prism.api import health
from prism.api.middleware import request_context
from prism.core.config import Environment, Settings, get_settings
from prism.core.errors import register_error_handlers
from prism.core.logging import configure_logging
from prism.db.session import create_engine, create_session_factory


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    configure_logging(settings.log_level)
    engine = create_engine(settings)

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await engine.dispose()

    is_production = settings.environment is Environment.PRODUCTION
    app = FastAPI(
        title="PRISM API",
        version="0.1.0",
        lifespan=lifespan,
        docs_url=None if is_production else "/api/docs",
        redoc_url=None,
        openapi_url=None if is_production else "/api/openapi.json",
    )
    app.state.engine = engine
    app.state.sessions = create_session_factory(engine)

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
    app.include_router(health.router, prefix="/api")
    return app
