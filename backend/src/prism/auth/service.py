"""Users, browser sessions and stored GitHub tokens."""

import hashlib
import secrets
import uuid
from datetime import UTC, datetime, timedelta

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, func, select
from sqlalchemy.dialects.postgresql import insert
from sqlalchemy.ext.asyncio import AsyncSession

from prism.auth.models import GitHubToken, User, UserSession
from prism.db.session import SessionFactory
from prism.github.client import reauthentication_required
from prism.github.oauth import GitHubOAuth, GrantRejectedError, TokenSet
from prism.github.schemas import GitHubUser

SESSION_LIFETIME = timedelta(days=7)
# Refresh a little early so a token does not expire in the middle of a request.
REFRESH_MARGIN = timedelta(minutes=5)


def _hash(token: str) -> bytes:
    return hashlib.sha256(token.encode()).digest()


class AuthService:
    def __init__(self, sessions: SessionFactory, oauth: GitHubOAuth, fernet: Fernet) -> None:
        self._sessions = sessions
        self._oauth = oauth
        self._fernet = fernet

    def _encrypted(self, tokens: TokenSet) -> dict[str, bytes | datetime | None]:
        refresh = tokens.refresh_token
        return {
            "access_token": self._fernet.encrypt(tokens.access_token.get_secret_value().encode()),
            "access_expires_at": tokens.access_expires_at,
            "refresh_token": self._fernet.encrypt(refresh.get_secret_value().encode())
            if refresh
            else None,
        }

    async def sign_in(self, profile: GitHubUser, tokens: TokenSet) -> str:
        """Create or update the user, store their tokens and return a new session cookie value."""
        details = {
            "login": profile.login,
            "name": profile.name,
            "avatar_url": profile.avatar_url,
        }
        encrypted = self._encrypted(tokens)
        cookie = secrets.token_urlsafe(32)
        async with self._sessions.begin() as db:
            user_id = (
                await db.execute(
                    insert(User)
                    .values(github_id=profile.id, **details)
                    .on_conflict_do_update(
                        index_elements=[User.github_id], set_=details | {"updated_at": func.now()}
                    )
                    .returning(User.id)
                )
            ).scalar_one()
            await db.execute(
                insert(GitHubToken)
                .values(user_id=user_id, **encrypted)
                .on_conflict_do_update(
                    index_elements=[GitHubToken.user_id],
                    set_=encrypted | {"updated_at": func.now()},
                )
            )
            await db.execute(delete(UserSession).where(UserSession.expires_at < func.now()))
            db.add(
                UserSession(
                    token_hash=_hash(cookie),
                    user_id=user_id,
                    expires_at=datetime.now(UTC) + SESSION_LIFETIME,
                )
            )
        return cookie

    async def user_for_cookie(self, cookie: str) -> User | None:
        async with self._sessions() as db:
            return (
                await db.execute(
                    select(User)
                    .join(UserSession, UserSession.user_id == User.id)
                    .where(
                        UserSession.token_hash == _hash(cookie),
                        UserSession.expires_at > func.now(),
                    )
                )
            ).scalar_one_or_none()

    async def sign_out(self, cookie: str) -> None:
        async with self._sessions.begin() as db:
            await db.execute(delete(UserSession).where(UserSession.token_hash == _hash(cookie)))

    async def access_token(self, user_id: uuid.UUID) -> str:
        """Return a usable GitHub token, refreshing it if it is about to expire."""
        async with self._sessions.begin() as db:
            return await self._access_token(db, user_id)

    async def _access_token(self, db: AsyncSession, user_id: uuid.UUID) -> str:
        # Refresh tokens work once, so the row lock makes parallel requests take turns.
        row = await db.get(GitHubToken, user_id, with_for_update=True)
        if row is None:
            raise reauthentication_required()
        try:
            expires_at = row.access_expires_at
            if expires_at is None or expires_at > datetime.now(UTC) + REFRESH_MARGIN:
                return self._fernet.decrypt(row.access_token).decode()
            if row.refresh_token is None:
                raise reauthentication_required()
            refresh_token = self._fernet.decrypt(row.refresh_token).decode()
        except InvalidToken as exc:  # the encryption key was changed
            raise reauthentication_required() from exc
        try:
            tokens = await self._oauth.refresh(refresh_token)
        except GrantRejectedError as exc:
            raise reauthentication_required() from exc
        for field, value in self._encrypted(tokens).items():
            setattr(row, field, value)
        return tokens.access_token.get_secret_value()

    async def delete_user(self, user_id: uuid.UUID) -> None:
        """Delete the user with their sessions and tokens."""
        async with self._sessions.begin() as db:
            await db.execute(delete(User).where(User.id == user_id))
