from __future__ import annotations

import logging
import time
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update

logger = logging.getLogger("bot.update")


def _describe(update: Update) -> tuple[str, str | None]:
    """Return (update type, coarse action) — never message content."""
    event = update.event
    if isinstance(event, Message):
        if event.text and event.text.startswith("/"):
            return "message", event.text.split()[0][:32]
        return "message", event.content_type
    if isinstance(event, CallbackQuery):
        # only the callback prefix, the opaque ref is not logged
        data = (event.data or "").split(":", 1)[0]
        return "callback_query", data[:32]
    return update.event_type, None


class LoggingMiddleware(BaseMiddleware):
    """Structured operational logging. Message content never reaches the logs."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        started = time.perf_counter()
        update_type, action = _describe(event) if isinstance(event, Update) else (type(event).__name__, None)
        update_id = getattr(event, "update_id", None)
        try:
            result = await handler(event, data)
        except Exception:
            logger.exception(
                "update failed",
                extra={"update_id": update_id, "update_type": update_type, "action": action},
            )
            raise
        logger.info(
            "update handled",
            extra={
                "update_id": update_id,
                "update_type": update_type,
                "action": action,
                "duration_ms": round((time.perf_counter() - started) * 1000, 2),
            },
        )
        return result
