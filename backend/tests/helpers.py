from urllib.parse import parse_qs, urlsplit

from httpx import AsyncClient, Response


async def start_login(client: AsyncClient) -> dict[str, str]:
    """Begin signing in and return the query sent to GitHub."""
    response = await client.get("/api/auth/github/login")
    assert response.status_code == 302
    url = urlsplit(response.headers["location"])
    assert (url.netloc, url.path) == ("github.com", "/login/oauth/authorize")
    return {key: values[0] for key, values in parse_qs(url.query).items()}


async def sign_in(client: AsyncClient) -> Response:
    query = await start_login(client)
    return await client.get(
        "/api/auth/github/callback", params={"code": "good-code", "state": query["state"]}
    )
