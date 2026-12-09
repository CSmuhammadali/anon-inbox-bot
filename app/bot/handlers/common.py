"""Shared helpers for handlers: error translation and safe message editing."""

from __future__ import annotations

import logging

from aiogram.exceptions import TelegramBadRequest
from aiogram.types import CallbackQuery, InlineKeyboardMarkup, Message

from app.bot import texts
from app.core.config import Settings
from app.services.errors import (
    ConversationUnavailable,
    DomainError,
    DuplicateReport,
    InboxNotFound,
    InboxUnavailable,
    InvalidPayload,
    MessageTooLong,
    NotAuthorized,
    RateLimited,
    SelfMessageError,
    UserBanned,
)

logger = logging.getLogger("bot.handlers")


def domain_error_text(error: DomainError, settings: Settings) -> str:
    """Map a domain error to copy that never leaks why it really failed."""
    match error:
        case RateLimited():
            return texts.RATE_LIMITED.format(retry_after=error.retry_after)
        case MessageTooLong():
            return texts.TOO_LONG.format(limit=error.limit)
        case InvalidPayload():
            return texts.EMPTY_MESSAGE
        case SelfMessageError():
            return texts.SELF_LINK
        case InboxNotFound():
            return texts.INVALID_LINK
        case InboxUnavailable():
            return texts.INBOX_UNAVAILABLE
        case ConversationUnavailable():
            return texts.REPLY_UNAVAILABLE
        case DuplicateReport():
            return texts.REPORT_DUPLICATE
        case NotAuthorized():
            return texts.EXPIRED_ACTION
        case UserBanned():
            return texts.BANNED
        case _:
            del settings
            return texts.GENERIC_ERROR


async def edit_or_send(
    callback: CallbackQuery, text: str, markup: InlineKeyboardMarkup | None = None
) -> None:
    """Edit the card in place; fall back to a new message when editing is impossible."""
    target = callback.message
    if isinstance(target, Message):
        try:
            await target.edit_text(text, reply_markup=markup)
            return
        except TelegramBadRequest as exc:
            if "message is not modified" in str(exc).lower():
                return
            logger.debug("edit failed, sending new message")
        except Exception:  # pragma: no cover - defensive
            logger.debug("edit failed, sending new message")
    if callback.bot is not None and callback.from_user is not None:
        await callback.bot.send_message(callback.from_user.id, text, reply_markup=markup)
