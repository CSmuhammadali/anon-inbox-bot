from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from typing import Any

from aiogram import BaseMiddleware
from aiogram.types import CallbackQuery, Message, TelegramObject, Update
from aiogram.types import User as TgUser

from app.bot import texts
from app.services.container import Services

logger = logging.getLogger("bot.user")


class UserContextMiddleware(BaseMiddleware):
    """Register/refresh the acting user and enforce bans before any handler runs."""

    async def __call__(
        self,
        handler: Callable[[TelegramObject, dict[str, Any]], Awaitable[Any]],
        event: TelegramObject,
        data: dict[str, Any],
    ) -> Any:
        tg_user: TgUser | None = data.get("event_from_user")
        if tg_user is None or tg_user.is_bot:
            return await handler(event, data)

        services: Services = data["services"]
        user = await services.users.get_or_register(
            telegram_user_id=tg_user.id,
            username=tg_user.username,
            first_name=tg_user.first_name,
            last_name=tg_user.last_name,
        )
        await services.commit()

        if user.is_banned:
            await self._notify_banned(event)
            logger.info("banned user blocked", extra={"user_ref": user.public_token[:4]})
            return None

        data["user"] = user
        return await handler(event, data)

    @staticmethod
    async def _notify_banned(event: TelegramObject) -> None:
        inner = event.event if isinstance(event, Update) else event
        try:
            if isinstance(inner, CallbackQuery):
                await inner.answer(texts.BANNED.replace("🚫 ", ""), show_alert=True)
            elif isinstance(inner, Message):
                await inner.answer(texts.BANNED)
        except Exception:  # pragma: no cover - best effort notification
            logger.warning("could not notify banned user")
