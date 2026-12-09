from __future__ import annotations

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import generate_public_token
from app.db.models import User


class UserRepository:
    """All reads/writes for `users`. No business rules live here."""

    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, user_id: int) -> User | None:
        return await self._session.get(User, user_id)

    async def get_by_telegram_id(self, telegram_user_id: int) -> User | None:
        stmt = select(User).where(User.telegram_user_id == telegram_user_id)
        return await self._session.scalar(stmt)

    async def get_by_public_token(self, token: str) -> User | None:
        stmt = select(User).where(User.public_token == token)
        return await self._session.scalar(stmt)

    async def create(
        self,
        *,
        telegram_user_id: int,
        username: str | None,
        first_name: str | None = None,
        last_name: str | None = None,
        token_bytes: int = 12,
    ) -> User:
        """Insert a user, retrying on the (astronomically unlikely) token collision."""
        last_error: Exception | None = None
        for _ in range(5):
            user = User(
                telegram_user_id=telegram_user_id,
                username=username,
                first_name=first_name,
                last_name=last_name,
                public_token=generate_public_token(token_bytes),
            )
            self._session.add(user)
            try:
                await self._session.flush()
            except IntegrityError as exc:
                await self._session.rollback()
                last_error = exc
                existing = await self.get_by_telegram_id(telegram_user_id)
                if existing is not None:  # concurrent /start won the race
                    return existing
                continue
            return user
        raise RuntimeError("could not allocate a unique public token") from last_error

    async def rotate_token(self, user: User, *, token_bytes: int = 12) -> User:
        for _ in range(5):
            user.public_token = generate_public_token(token_bytes)
            try:
                await self._session.flush()
            except IntegrityError:
                await self._session.rollback()
                continue
            return user
        raise RuntimeError("could not allocate a unique public token")

    async def touch_profile(
        self, user: User, *, username: str | None, first_name: str | None, last_name: str | None
    ) -> User:
        changed = False
        if user.username != username:
            user.username = username
            changed = True
        if user.first_name != first_name:
            user.first_name = first_name
            changed = True
        if user.last_name != last_name:
            user.last_name = last_name
            changed = True
        if changed:
            await self._session.flush()
        return user

    async def set_banned(self, user: User, *, banned: bool, reason: str | None = None) -> User:
        user.is_banned = banned
        user.ban_reason = reason if banned else None
        await self._session.flush()
        return user

    async def set_flags(
        self, user: User, *, inbox_open: bool | None = None, notifications_enabled: bool | None = None
    ) -> User:
        if inbox_open is not None:
            user.inbox_open = inbox_open
        if notifications_enabled is not None:
            user.notifications_enabled = notifications_enabled
        await self._session.flush()
        return user

    async def count(self, *, banned: bool | None = None) -> int:
        stmt = select(func.count(User.id))
        if banned is not None:
            stmt = stmt.where(User.is_banned == banned)
        return int(await self._session.scalar(stmt) or 0)

    async def list_recent(self, *, limit: int = 20, offset: int = 0) -> list[User]:
        stmt = (
            select(User)
            .order_by(User.created_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self._session.scalars(stmt))

    async def list_banned(self, *, limit: int = 20, offset: int = 0) -> list[User]:
        stmt = (
            select(User)
            .where(User.is_banned.is_(True))
            .order_by(User.updated_at.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self._session.scalars(stmt))

    async def iter_active_telegram_ids(self, *, chunk_size: int = 500):
        """Yield telegram ids of non-banned users for broadcasting."""
        offset = 0
        while True:
            stmt = (
                select(User.telegram_user_id)
                .where(User.is_banned.is_(False))
                .order_by(User.id)
                .limit(chunk_size)
                .offset(offset)
            )
            rows = list(await self._session.scalars(stmt))
            if not rows:
                return
            for row in rows:
                yield row
            offset += chunk_size

    async def deactivate_unreachable(self, telegram_user_id: int) -> None:
        """Mark inbox closed when Telegram tells us the chat is gone."""
        await self._session.execute(
            update(User).where(User.telegram_user_id == telegram_user_id).values(inbox_open=False)
        )
