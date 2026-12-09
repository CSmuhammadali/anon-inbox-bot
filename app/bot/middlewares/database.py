from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import Settings
from app.services.container import build_services
from app.services.rate_limit import RateLimiter


class DatabaseMiddleware(BaseMiddleware):
    """One session (and one service container) per update.

    Handlers may commit explicitly before doing external I/O; whatever is left
    pending is committed here, and any exception rolls the whole update back.
    """

    def __init__(
        self,
        sessionmaker: async_sessionmaker[AsyncSession],
        settings: Settings,
        limiter: RateLimiter,
    ) -> None:
        self._sessionmaker = sessionmaker
        self._settings = settings
        self._limiter = limiter

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        async with self._sessionmaker() as session:
            services = build_services(session=session, settings=self._settings, limiter=self._limiter)
            data["session"] = session
            data["services"] = services
            data["settings"] = self._settings
            try:
                result = await handler(event, data)
            except Exception:
                await session.rollback()
                raise
            if session.in_transaction():
                await session.commit()
            return result
