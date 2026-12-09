"""Telegram-side delivery of anonymous content.

Messages are always **re-created** by the bot, never forwarded: Telegram's
native forward carries the original author's identity.
"""

from __future__ import annotations

import asyncio
import logging
from enum import StrEnum

from aiogram import Bot
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest, TelegramForbiddenError, TelegramRetryAfter

from app.bot import texts
from app.bot.keyboards import inline
from app.db.models import SenderRole
from app.services.messages import OutgoingMessage

logger = logging.getLogger("bot.delivery")


class DeliveryOutcome(StrEnum):
    DELIVERED = "delivered"
    UNREACHABLE = "unreachable"
    FAILED = "failed"


class DeliveryService:
    def __init__(self, bot: Bot) -> None:
        self._bot = bot

    async def deliver(self, outgoing: OutgoingMessage) -> tuple[DeliveryOutcome, int | None]:
        message = outgoing.message
        body = (
            texts.NEW_REPLY if outgoing.is_reply else texts.NEW_MESSAGE
        ).format(content=texts.esc(message.content or ""))
        # The inbox owner (recipient of an INITIATOR message) gets block/delete too.
        owner_view = message.sender_role == SenderRole.INITIATOR
        keyboard = inline.message_actions(message.public_id, owner_view=owner_view)

        for attempt in range(2):
            try:
                sent = await self._bot.send_message(
                    chat_id=outgoing.recipient_telegram_id,
                    text=body,
                    reply_markup=keyboard,
                    parse_mode=ParseMode.HTML,
                    disable_notification=not outgoing.recipient_notifications,
                )
            except TelegramRetryAfter as exc:
                if attempt == 0:
                    await asyncio.sleep(min(exc.retry_after, 5))
                    continue
                logger.warning("delivery throttled", extra={"message_ref": message.public_id[:4]})
                return DeliveryOutcome.FAILED, None
            except TelegramForbiddenError:
                # bot blocked by the user, or the account was deleted
                logger.info("recipient unreachable", extra={"message_ref": message.public_id[:4]})
                return DeliveryOutcome.UNREACHABLE, None
            except TelegramBadRequest as exc:
                logger.warning(
                    "delivery rejected",
                    extra={"message_ref": message.public_id[:4], "reason": type(exc).__name__},
                )
                return DeliveryOutcome.FAILED, None
            except Exception:
                logger.exception("unexpected delivery failure")
                return DeliveryOutcome.FAILED, None
            return DeliveryOutcome.DELIVERED, sent.message_id
        return DeliveryOutcome.FAILED, None
