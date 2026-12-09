from __future__ import annotations

import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject


class ThrottlingMiddleware(BaseMiddleware):
    """Cheap per-user flood guard for *every* interaction.

    Business-level quotas (messages per minute/hour/day) live in the message
    service; this only protects the bot process from button mashing.
    """

    def __init__(self, interval_seconds: float = 0.5, clock: Callable[[], float] = time.monotonic) -> None:
        self._interval = interval_seconds
        self._clock = clock
        self._last: dict[int, float] = {}

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user = data.get("event_from_user")
        if tg_user is None or self._interval <= 0:
            return await handler(event, data)

        now = self._clock()
        last = self._last.get(tg_user.id)
        if last is not None and now - last < self._interval:
            if isinstance(event, CallbackQuery):
                await event.answer("Please slow down", show_alert=False)
            elif isinstance(event, Message):
                pass  # silently drop: answering would double the flood
            return None
        self._last[tg_user.id] = now
        if len(self._last) > 50_000:  # bound memory
            cutoff = now - max(self._interval * 100, 60)
            self._last = {key: value for key, value in self._last.items() if value > cutoff}
        return await handler(event, data)
