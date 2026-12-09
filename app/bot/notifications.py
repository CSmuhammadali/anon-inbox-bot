from __future__ import annotations

import logging
from collections.abc import Iterable

from aiogram import Bot

logger = logging.getLogger("bot.notifications")


async def notify_admins(bot: Bot, admin_ids: Iterable[int], text: str) -> None:
    """Best-effort admin ping. Never carries user content."""
    for admin_id in admin_ids:
        try:
            await bot.send_message(admin_id, text)
        except Exception:  # pragma: no cover - admin may have never started the bot
            logger.info("admin notification failed", extra={"admin": admin_id})
