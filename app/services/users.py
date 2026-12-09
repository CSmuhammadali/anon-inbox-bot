from __future__ import annotations

from app.core.config import Settings
from app.core.security import is_valid_public_ref
from app.db.models import User
from app.db.repositories import UserRepository
from app.services.errors import InboxNotFound, SelfMessageError


class UserService:
    def __init__(self, repo: UserRepository, settings: Settings) -> None:
        self._repo = repo
        self._settings = settings

    async def get_or_register(
        self,
        *,
        telegram_user_id: int,
        username: str | None,
        first_name: str | None = None,
        last_name: str | None = None,
    ) -> User:
        """Idempotent registration: safe to call on every update."""
        user = await self._repo.get_by_telegram_id(telegram_user_id)
        if user is None:
            user = await self._repo.create(
                telegram_user_id=telegram_user_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
                token_bytes=self._settings.public_token_bytes,
            )
        else:
            await self._repo.touch_profile(
                user, username=username, first_name=first_name, last_name=last_name
            )
        return user

    async def resolve_inbox(self, token: object, *, viewer: User) -> User:
        """Resolve a deep-link token to its owner.

        Every failure mode raises the *same* error so that the caller cannot
        distinguish "no such inbox" from "banned owner" and enumerate users.
        """
        if not is_valid_public_ref(token):
            raise InboxNotFound
        owner = await self._repo.get_by_public_token(str(token))
        if owner is None or owner.is_banned:
            raise InboxNotFound
        if owner.id == viewer.id:
            raise SelfMessageError
        return owner

    async def rotate_token(self, user: User) -> User:
        return await self._repo.rotate_token(user, token_bytes=self._settings.public_token_bytes)

    async def set_inbox_open(self, user: User, *, is_open: bool) -> User:
        return await self._repo.set_flags(user, inbox_open=is_open)

    async def set_notifications(self, user: User, *, enabled: bool) -> User:
        return await self._repo.set_flags(user, notifications_enabled=enabled)

    def iter_active_telegram_ids(self, *, chunk_size: int = 500):
        """Async iterator of chat ids for broadcasts (banned users excluded)."""
        return self._repo.iter_active_telegram_ids(chunk_size=chunk_size)

    def personal_link(self, user: User) -> str:
        return self._settings.personal_link(user.public_token)

    async def get_by_public_token(self, token: str) -> User | None:
        if not is_valid_public_ref(token):
            return None
        return await self._repo.get_by_public_token(token)

    async def list_recent(self, *, limit: int = 20, offset: int = 0) -> list[User]:
        return await self._repo.list_recent(limit=limit, offset=offset)
