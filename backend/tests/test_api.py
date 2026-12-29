from httpx import ASGITransport, AsyncClient
from pydantic import SecretStr

from prism.core.config import Environment, Settings
from prism.main import create_app

UNREACHABLE = SecretStr("postgresql+asyncpg://user:hunter2@127.0.0.1:1/none")


def client_for(settings: Settings) -> tuple[AsyncClient, object]:
    app = create_app(settings)
    return AsyncClient(transport=ASGITransport(app), base_url="http://test"), app


async def test_live_and_ready(client: AsyncClient) -> None:
    for path in ("/api/health/live", "/api/health/ready"):
        response = await client.get(path)
        assert response.status_code == 200
        assert response.json() == {"status": "ok"}
        assert response.headers["X-Request-ID"]


async def test_ready_reports_unreachable_database_without_leaking_details() -> None:
    client, _ = client_for(Settings(database_url=UNREACHABLE))
    async with client:
        response = await client.get("/api/health/ready")
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "database_unavailable"
    assert "hunter2" not in response.text


async def test_unknown_path_uses_error_shape(client: AsyncClient) -> None:
    response = await client.get("/api/nope")
    assert response.status_code == 404
    error = response.json()["error"]
    assert error["code"] == "not_found"
    assert error["request_id"] == response.headers["X-Request-ID"]


async def test_unexpected_error_is_generic_and_keeps_cors_headers() -> None:
    client, app = client_for(Settings(database_url=UNREACHABLE))

    @app.get("/boom")  # type: ignore[attr-defined]
    async def boom() -> None:
        raise RuntimeError("private detail")

    async with client:
        response = await client.get("/boom", headers={"Origin": "http://localhost:5173"})
    assert response.status_code == 500
    assert response.json()["error"]["code"] == "internal_error"
    assert "private detail" not in response.text
    assert response.headers["access-control-allow-origin"] == "http://localhost:5173"


async def test_validation_error_does_not_echo_input() -> None:
    client, app = client_for(Settings(database_url=UNREACHABLE))

    @app.get("/number")  # type: ignore[attr-defined]
    async def number(n: int) -> int:
        return n

    async with client:
        response = await client.get("/number", params={"n": "my-secret"})
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "validation_error"
    assert "my-secret" not in response.text


async def test_cors_rejects_other_origins(client: AsyncClient) -> None:
    response = await client.get("/api/health/live", headers={"Origin": "https://evil.example"})
    assert "access-control-allow-origin" not in response.headers


async def test_docs_are_hidden_in_production() -> None:
    client, _ = client_for(Settings(database_url=UNREACHABLE, environment=Environment.PRODUCTION))
    async with client:
        assert (await client.get("/api/docs")).status_code == 404
        assert (await client.get("/api/openapi.json")).status_code == 404
