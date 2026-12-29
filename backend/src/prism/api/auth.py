import json
import logging
import secrets
from http import HTTPStatus

from cryptography.fernet import Fernet, InvalidToken
from fastapi import APIRouter, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel, ConfigDict

from prism.api.dependencies import SESSION_COOKIE, AppSettings, Auth, CurrentUser
from prism.auth.service import SESSION_LIFETIME
from prism.core.errors import AppError
from prism.github.client import GitHubClient
from prism.github.oauth import GitHubOAuth, GrantRejectedError

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/auth", tags=["auth"])

LOGIN_COOKIE = "prism_login"
LOGIN_COOKIE_PATH = "/api/auth/github"
LOGIN_SECONDS = 600


class Me(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    login: str
    name: str | None
    avatar_url: str | None


@router.get("/github/login", status_code=HTTPStatus.FOUND, response_class=RedirectResponse)
async def login(request: Request, settings: AppSettings) -> RedirectResponse:
    """Send the browser to GitHub to sign in."""
    if not settings.github_configured:
        return _back_to_app(settings.public_origin, "github_not_configured")
    oauth: GitHubOAuth = request.app.state.oauth
    fernet: Fernet = request.app.state.fernet
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(48)
    response = RedirectResponse(oauth.authorize_url(state, verifier), HTTPStatus.FOUND)
    response.set_cookie(
        LOGIN_COOKIE,
        fernet.encrypt(json.dumps([state, verifier]).encode()).decode(),
        max_age=LOGIN_SECONDS,
        path=LOGIN_COOKIE_PATH,
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return response


def _back_to_app(origin: str, error: str | None = None) -> RedirectResponse:
    query = f"?auth_error={error}" if error else ""
    response = RedirectResponse(f"{origin}/{query}", HTTPStatus.FOUND)
    response.delete_cookie(LOGIN_COOKIE, path=LOGIN_COOKIE_PATH)
    return response


def _verifier_for(request: Request, state: str | None) -> str | None:
    """Return the PKCE verifier if this browser started the sign-in that `state` belongs to."""
    fernet: Fernet = request.app.state.fernet
    try:
        raw = fernet.decrypt(request.cookies.get(LOGIN_COOKIE, ""), ttl=LOGIN_SECONDS)
    except InvalidToken:
        return None
    expected, verifier = json.loads(raw)
    if not state or not secrets.compare_digest(state.encode(), str(expected).encode()):
        return None
    return str(verifier)


@router.get("/github/callback", status_code=HTTPStatus.FOUND, response_class=RedirectResponse)
async def callback(
    request: Request,
    settings: AppSettings,
    auth: Auth,
    code: str | None = None,
    state: str | None = None,
    error: str | None = None,
) -> RedirectResponse:
    """GitHub sends the browser here after sign-in."""
    origin = settings.public_origin
    verifier = _verifier_for(request, state)
    if verifier is None:
        return _back_to_app(origin, "sign_in_expired")
    if error or not code:
        return _back_to_app(origin, "sign_in_cancelled")

    oauth: GitHubOAuth = request.app.state.oauth
    try:
        tokens = await oauth.exchange_code(code, verifier)
        token = tokens.access_token.get_secret_value()
        profile = await GitHubClient(request.app.state.http, token).user()
    except GrantRejectedError:
        return _back_to_app(origin, "sign_in_rejected")
    except AppError as exc:
        logger.warning("sign-in failed", extra={"reason": exc.code})
        return _back_to_app(origin, "github_unavailable")

    response = _back_to_app(origin)
    response.set_cookie(
        SESSION_COOKIE,
        await auth.sign_in(profile, tokens),
        max_age=int(SESSION_LIFETIME.total_seconds()),
        httponly=True,
        secure=settings.secure_cookies,
        samesite="lax",
    )
    return response


@router.get("/me")
async def me(user: CurrentUser) -> Me:
    """The signed-in user."""
    return Me.model_validate(user)


@router.post("/logout", status_code=HTTPStatus.NO_CONTENT)
async def logout(request: Request, response: Response, auth: Auth) -> None:
    """End this browser's session."""
    if cookie := request.cookies.get(SESSION_COOKIE):
        await auth.sign_out(cookie)
    response.delete_cookie(SESSION_COOKIE)


class DeletedAccount(BaseModel):
    # False when the user should remove the app's access on GitHub themselves.
    github_access_revoked: bool


@router.delete("/me")
async def delete_me(
    request: Request, response: Response, user: CurrentUser, auth: Auth
) -> DeletedAccount:
    """Delete the user's PRISM data and revoke its access on GitHub."""
    oauth: GitHubOAuth = request.app.state.oauth
    try:
        revoked = await oauth.revoke(await auth.access_token(user.id))
    except AppError:
        revoked = False
    await auth.delete_user(user.id)
    response.delete_cookie(SESSION_COOKIE)
    return DeletedAccount(github_access_revoked=revoked)
