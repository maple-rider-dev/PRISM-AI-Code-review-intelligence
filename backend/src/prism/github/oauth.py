"""GitHub App user authorization: sign-in, token refresh and revocation."""

import base64
import hashlib
import logging
from datetime import UTC, datetime, timedelta
from typing import Self
from urllib.parse import urlencode

import httpx
from pydantic import BaseModel, SecretStr, ValidationError

from prism.core.config import Settings
from prism.github.client import API_URL, github_unavailable

logger = logging.getLogger(__name__)

AUTHORIZE_URL = "https://github.com/login/oauth/authorize"
TOKEN_URL = "https://github.com/login/oauth/access_token"  # noqa: S105 - not a secret


class GrantRejectedError(Exception):
    """GitHub refused the code or refresh token."""


class _TokenResponse(BaseModel):
    access_token: SecretStr
    expires_in: int | None = None
    refresh_token: SecretStr | None = None


class TokenSet(BaseModel):
    access_token: SecretStr
    access_expires_at: datetime | None
    refresh_token: SecretStr | None


class GitHubOAuth:
    def __init__(
        self, http: httpx.AsyncClient, client_id: str, client_secret: SecretStr, redirect_uri: str
    ) -> None:
        self._http = http
        self._client_id = client_id
        self._client_secret = client_secret
        self._redirect_uri = redirect_uri

    @classmethod
    def from_settings(cls, http: httpx.AsyncClient, settings: Settings) -> Self:
        return cls(
            http,
            settings.github_client_id,
            settings.github_client_secret,
            redirect_uri=f"{settings.public_origin}/api/auth/github/callback",
        )

    def authorize_url(self, state: str, code_verifier: str) -> str:
        digest = hashlib.sha256(code_verifier.encode()).digest()
        query = {
            "client_id": self._client_id,
            "redirect_uri": self._redirect_uri,
            "state": state,
            "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            "code_challenge_method": "S256",
        }
        return f"{AUTHORIZE_URL}?{urlencode(query)}"

    async def exchange_code(self, code: str, code_verifier: str) -> TokenSet:
        return await self._request_token(
            {"code": code, "code_verifier": code_verifier, "redirect_uri": self._redirect_uri}
        )

    async def refresh(self, refresh_token: str) -> TokenSet:
        return await self._request_token(
            {"grant_type": "refresh_token", "refresh_token": refresh_token}
        )

    async def _request_token(self, data: dict[str, str]) -> TokenSet:
        credentials = {
            "client_id": self._client_id,
            "client_secret": self._client_secret.get_secret_value(),
        }
        try:
            response = await self._http.post(
                TOKEN_URL, data=credentials | data, headers={"Accept": "application/json"}
            )
            body = response.json()
        except (httpx.TransportError, ValueError) as exc:
            raise github_unavailable() from exc
        # GitHub reports rejected grants with status 200 and an "error" field.
        if isinstance(body, dict) and "error" in body:
            logger.warning("GitHub rejected a grant", extra={"reason": str(body["error"])})
            raise GrantRejectedError
        try:
            token = _TokenResponse.model_validate(body)
        except ValidationError as exc:
            raise github_unavailable() from exc
        expires_at = (
            datetime.now(UTC) + timedelta(seconds=token.expires_in) if token.expires_in else None
        )
        return TokenSet(
            access_token=token.access_token,
            access_expires_at=expires_at,
            refresh_token=token.refresh_token,
        )

    async def revoke(self, access_token: str) -> bool:
        """Remove the user's authorization on GitHub. Returns whether GitHub confirmed it."""
        try:
            response = await self._http.request(
                "DELETE",
                f"{API_URL}/applications/{self._client_id}/grant",
                auth=(self._client_id, self._client_secret.get_secret_value()),
                json={"access_token": access_token},
            )
        except httpx.TransportError:
            return False
        return response.status_code == 204
