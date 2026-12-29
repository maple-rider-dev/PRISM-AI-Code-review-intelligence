from http import HTTPStatus
from typing import Annotated, cast

from fastapi import Depends, Request

from prism.auth.models import User
from prism.auth.service import AuthService
from prism.core.config import Settings
from prism.core.errors import AppError
from prism.github.client import GitHubClient

SESSION_COOKIE = "prism_session"


def get_app_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_auth(request: Request) -> AuthService:
    return cast(AuthService, request.app.state.auth)


AppSettings = Annotated[Settings, Depends(get_app_settings)]
Auth = Annotated[AuthService, Depends(get_auth)]


async def get_current_user(request: Request, auth: Auth) -> User:
    cookie = request.cookies.get(SESSION_COOKIE)
    user = await auth.user_for_cookie(cookie) if cookie else None
    if user is None:
        raise AppError("Sign in to continue.", code="not_signed_in", status=HTTPStatus.UNAUTHORIZED)
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


async def get_github(request: Request, user: CurrentUser, auth: Auth) -> GitHubClient:
    """A GitHub client that can see only what the signed-in user can see."""
    return GitHubClient(request.app.state.http, await auth.access_token(user.id))


GitHub = Annotated[GitHubClient, Depends(get_github)]


async def verify_origin(request: Request, settings: AppSettings) -> None:
    """Block state-changing requests sent by other websites (CSRF)."""
    origin = request.headers.get("origin")
    if request.method in ("GET", "HEAD", "OPTIONS") or origin is None:
        return
    if origin != settings.public_origin and origin not in settings.cors_origins:
        raise AppError(
            "This request came from another website.",
            code="origin_not_allowed",
            status=HTTPStatus.FORBIDDEN,
        )
