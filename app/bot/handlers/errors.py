from __future__ import annotations

import logging

from aiogram import Router
from aiogram.types import CallbackQuery, ErrorEvent, Message

from app.bot import texts
from app.services.errors import DomainError

logger = logging.getLogger("bot.errors")

router = Router(name="errors")


@router.errors()
async def on_error(event: ErrorEvent) -> bool:
    """Last-resort handler: log the technical detail, show friendly copy.

    Nothing is swallowed silently — everything lands in the structured log with
    the update id, but never with message content.
    """
    update = event.update
    inner = update.event if update is not None else None
    logger.exception(
        "unhandled error",
        exc_info=event.exception,
        extra={
            "update_id": getattr(update, "update_id", None),
            "update_type": getattr(update, "event_type", None),
            "domain": isinstance(event.exception, DomainError),
        },
    )
    try:
        if isinstance(inner, CallbackQuery):
            await inner.answer(texts.GENERIC_ERROR.replace("😕 ", ""), show_alert=True)
        elif isinstance(inner, Message):
            await inner.answer(texts.GENERIC_ERROR)
    except Exception:  # pragma: no cover - the chat may be unreachable
        logger.warning("could not deliver error notice")
    return True
