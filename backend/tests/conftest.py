"""Tests run against a separate PostgreSQL database named prism_test."""

import asyncio
import os
from collections.abc import AsyncIterator
from pathlib import Path

import asyncpg
import pytest
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from httpx import ASGITransport, AsyncClient, MockTransport
from pydantic import SecretStr
from sqlalchemy import make_url, text
from sqlalchemy.ext.asyncio import AsyncEngine

from prism.analysis import semgrep
from prism.core.config import Environment, Settings, get_settings
from prism.db.session import SessionFactory, create_engine, create_session_factory
from prism.main import create_app
from tests.fake_github import FakeGitHub

TEST_DATABASE = "prism_test"
BACKEND = Path(__file__).resolve().parents[1]


async def recreate_database(admin_dsn: str, name: str) -> None:
    connection = await asyncpg.connect(admin_dsn, timeout=5)
    try:
        await connection.execute(f"DROP DATABASE IF EXISTS {name} WITH (FORCE)")
        await connection.execute(f"CREATE DATABASE {name}")
    finally:
        await connection.close()


@pytest.fixture(scope="session")
def settings() -> Settings:
    """Create the test database and migrate it, so the migrations are tested as well."""
    url = make_url(Settings().database_url.get_secret_value())
    admin = url.set(drivername="postgresql").render_as_string(hide_password=False)
    asyncio.run(recreate_database(admin, TEST_DATABASE))

    test_url = url.set(database=TEST_DATABASE).render_as_string(hide_password=False)
    os.environ["PRISM_DATABASE_URL"] = test_url
    get_settings.cache_clear()
    command.upgrade(Config(BACKEND / "alembic.ini"), "head")
    return Settings(
        database_url=SecretStr(test_url),
        environment=Environment.TEST,
        encryption_key=SecretStr(Fernet.generate_key().decode()),
        github_client_id="client-id",
        github_client_secret=SecretStr("client-secret"),
    )


@pytest.fixture
async def engine(settings: Settings) -> AsyncIterator[AsyncEngine]:
    engine = create_engine(settings)
    async with engine.begin() as connection:
        await connection.execute(text("TRUNCATE jobs, users CASCADE"))
    yield engine
    await engine.dispose()


@pytest.fixture
def sessions(engine: AsyncEngine) -> SessionFactory:
    return create_session_factory(engine)


@pytest.fixture
def github() -> FakeGitHub:
    return FakeGitHub()


@pytest.fixture
async def client(
    settings: Settings, engine: AsyncEngine, github: FakeGitHub
) -> AsyncIterator[AsyncClient]:
    app = create_app(settings, github_transport=MockTransport(github))
    async with AsyncClient(
        transport=ASGITransport(app), base_url="http://localhost:5173"
    ) as client:
        yield client
    await app.state.engine.dispose()


@pytest.fixture(autouse=True)
def _semgrep(request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch) -> None:
    """Starting Semgrep takes seconds, so only tests marked `semgrep` run the real program."""
    if request.node.get_closest_marker("semgrep"):
        return

    async def nothing_found(_: object) -> semgrep.Report:
        return semgrep.Report()

    monkeypatch.setattr(semgrep, "check", nothing_found)
