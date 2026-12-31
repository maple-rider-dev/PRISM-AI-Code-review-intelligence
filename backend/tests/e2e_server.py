"""The real API, worker and database with a fake GitHub, for trying PRISM in a browser.

Run with: uv run python -m tests.e2e_server [--real-model]
It serves port 8001 and uses its own database, prism_e2e, which it recreates.
"""

import asyncio
import contextlib
import os
import sys
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path
from urllib.parse import urlencode

import uvicorn
from alembic import command
from alembic.config import Config
from cryptography.fernet import Fernet
from fastapi import FastAPI
from fastapi.responses import RedirectResponse
from httpx import MockTransport
from pydantic import SecretStr
from sqlalchemy import make_url

from prism.core.config import Environment, Settings, get_settings
from prism.db.session import create_session_factory
from prism.github import oauth
from prism.github.client import create_http_client
from prism.jobs import worker
from prism.jobs.context import WorkerContext
from prism.main import create_app
from tests.conftest import recreate_database
from tests.fake_github import FakeGitHub, content, file, pull
from tests.fake_model import FakeModel, claim

DATABASE = "prism_e2e"
PORT = 8001
REPO = "/repos/acme/shop"

OLD = '''"""Orders."""

import sqlite3


def find_order(db: sqlite3.Connection, number: str):
    return db.execute("SELECT * FROM orders WHERE number = ?", (number,)).fetchone()
'''
NEW = '''"""Orders."""

import sqlite3


def find_order(db: sqlite3.Connection, number: str):
    query = f"SELECT * FROM orders WHERE number = '{number}'"
    return db.execute(query).fetchone()


def average_total(totals: list[float]) -> float:
    """Average order total, or 0 when there are no orders."""
    return sum(totals) / len(totals)
'''
PATCH = """@@ -4,4 +4,10 @@ import sqlite3
 
 
 def find_order(db: sqlite3.Connection, number: str):
-    return db.execute("SELECT * FROM orders WHERE number = ?", (number,)).fetchone()
+    query = f"SELECT * FROM orders WHERE number = '{number}'"
+    return db.execute(query).fetchone()
+
+
+def average_total(totals: list[float]) -> float:
+    \"\"\"Average order total, or 0 when there are no orders.\"\"\"
+    return sum(totals) / len(totals)"""


def fake_github() -> FakeGitHub:
    github = FakeGitHub()
    repository = {
        "id": 9,
        "owner": {"login": "acme"},
        "name": "shop",
        "private": True,
        "language": "Python",
        "description": "Online shop",
        "default_branch": "main",
    }
    detail = pull(
        title="Find orders <b>faster</b>",
        body="Adds the average total.\n<img src=x onerror=\"document.title='hacked'\">",
        additions=9,
        changed_files=2,
    )
    image = file("docs/logo.png", status="added", additions=0, deletions=0)
    readme = file("README.md", patch="@@ -1 +1,2 @@\n # Shop\n+Sells <script>things</script>")
    del image["patch"]
    files = [file("shop/orders.py", patch=PATCH, additions=8), readme, image]
    github.routes |= {
        "/user/installations": {
            "installations": [
                {"id": 5, "account": {"login": "acme"}, "repository_selection": "selected"}
            ]
        },
        "/user/installations/5/repositories": {"repositories": [repository]},
        f"{REPO}/pulls": [detail],
        f"{REPO}/pulls/7": detail,
        f"{REPO}/pulls/7/reviews": [],
        f"{REPO}/pulls/7/files": files,
        f"{REPO}/compare/{'b' * 40}...{'a' * 40}": {"files": files},
        f"{REPO}/contents/shop/orders.py": content(NEW),
    }
    return github


def fake_model() -> FakeModel:
    code = "    return sum(totals) / len(totals)"
    return FakeModel(
        claim(13, code, title="Division by zero when there are no orders", severity="high"),
        claim(3, "this code does not exist", title="Invented finding"),
    )


def e2e_settings() -> Settings:
    base = Settings()
    url = make_url(base.database_url.get_secret_value())
    admin = url.set(drivername="postgresql").render_as_string(hide_password=False)
    asyncio.run(recreate_database(admin, DATABASE))
    target = url.set(database=DATABASE).render_as_string(hide_password=False)
    os.environ["PRISM_DATABASE_URL"] = target
    get_settings.cache_clear()
    command.upgrade(Config(Path(__file__).resolve().parents[1] / "alembic.ini"), "head")
    return base.model_copy(
        update={
            "database_url": SecretStr(target),
            "environment": Environment.TEST,
            "encryption_key": SecretStr(Fernet.generate_key().decode()),
            "github_client_id": "client-id",
            "github_client_secret": SecretStr("client-secret"),
        }
    )


def build(settings: Settings, *, real_model: bool) -> FastAPI:
    # Stands in for GitHub's sign-in page, which would approve and send the user back.
    oauth.AUTHORIZE_URL = "/api/e2e/authorize"
    app = create_app(settings, github_transport=MockTransport(fake_github()))
    api_lifespan = app.router.lifespan_context

    @app.get("/api/e2e/authorize")
    async def authorize(state: str) -> RedirectResponse:
        query = urlencode({"code": "good-code", "state": state})
        return RedirectResponse(f"/api/auth/github/callback?{query}")

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with api_lifespan(app), create_http_client() as http:
            sessions = create_session_factory(app.state.engine)
            model = worker.create_model(http, settings) if real_model else fake_model()
            context = WorkerContext(sessions, app.state.auth, app.state.http, model)
            task = asyncio.create_task(
                worker.run_forever(sessions, worker.bind_handlers(context), poll_seconds=0.5)
            )
            yield
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task

    app.router.lifespan_context = lifespan
    return app


if __name__ == "__main__":
    app = build(e2e_settings(), real_model="--real-model" in sys.argv)
    uvicorn.run(app, host="127.0.0.1", port=PORT, log_config=None)
