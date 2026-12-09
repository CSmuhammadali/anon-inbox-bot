from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any, Protocol

from aiogram import BaseMiddleware
from aiogram.types import TelegramObject

logger = logging.getLogger("bot.idempotency")


class Guard(Protocol):
    async def seen(self, key: str) -> bool: ...


class IdempotencyMiddleware(BaseMiddleware):
    """Drop updates Telegram re-delivers after a timeout or restart.

    Without this, a retried update would create a duplicate anonymous message.
    """

    def __init__(self, guard: Guard) -> None:
        self._guard = guard

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        update_id = getattr(event, "update_id", None)
        if update_id is not None and await self._guard.seen(f"update:{update_id}"):
            logger.info("duplicate update skipped", extra={"update_id": update_id})
            return None
        return await handler(event, data)
