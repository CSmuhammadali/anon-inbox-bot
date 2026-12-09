from __future__ import annotations

from aiogram.filters import BaseFilter
from aiogram.types import CallbackQuery, Message, TelegramObject

from app.core.config import Settings


class IsAdmin(BaseFilter):
    """Admin ids come from configuration only — never hardcoded, never from input."""

    async def __call__(self, event: TelegramObject, settings: Settings) -> bool:
        if isinstance(event, (Message, CallbackQuery)):
            user = event.from_user
            return user is not None and user.id in settings.admin_ids
        return False


__all__ = ["IsAdmin"]
