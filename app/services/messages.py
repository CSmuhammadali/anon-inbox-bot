from __future__ import annotations

from dataclasses import dataclass

from app.core.config import Settings
from app.core.security import is_valid_public_ref
from app.db.models import (
    Conversation,
    DeliveryStatus,
    Message,
    MessageType,
    ModerationStatus,
    SenderRole,
    User,
)
from app.db.repositories import ConversationRepository, MessageRepository, UserRepository
from app.services.conversations import ConversationService
from app.services.errors import (
    ConversationUnavailable,
    InvalidPayload,
    MessageTooLong,
    NotAuthorized,
    RateLimited,
    UserBanned,
)
from app.services.rate_limit import LimitRule, RateLimiter


@dataclass(frozen=True, slots=True)
class OutgoingMessage:
    """Everything the Telegram layer needs to deliver one message.

    Carries the recipient's chat id because delivery obviously requires it, but
    nothing in here is ever rendered into another user's message text.
    """

    message: Message
    conversation: Conversation
    recipient_telegram_id: int
    recipient_notifications: bool
    is_reply: bool


class MessageService:
    """Creation + authorization of anonymous messages. No Telegram calls here."""

    def __init__(
        self,
        *,
        messages: MessageRepository,
        conversations: ConversationRepository,
        users: UserRepository,
        conversation_service: ConversationService,
        limiter: RateLimiter,
        limit_rules: tuple[LimitRule, ...],
        settings: Settings,
    ) -> None:
        self._messages = messages
        self._conversations = conversations
        self._users = users
        self._conversation_service = conversation_service
        self._limiter = limiter
        self._rules = limit_rules
        self._settings = settings

    # --- validation -----------------------------------------------------

    def _clean_text(self, text: object) -> str:
        if not isinstance(text, str):
            raise InvalidPayload
        cleaned = text.strip()
        if not cleaned:
            raise InvalidPayload
        if len(cleaned) > self._settings.max_message_length:
            raise MessageTooLong(self._settings.max_message_length)
        return cleaned

    async def guard_link_probe(self, user: User) -> None:
        """Throttle deep-link resolution attempts.

        Tokens are already unguessable (>= 96 bits); this makes an online
        brute-force attempt pointless rather than merely impractical.
        """
        rule = LimitRule("probe", max(10, self._settings.rate_limit_per_minute * 5), 60)
        decision = await self._limiter.hit(f"probe:{user.id}", (rule,))
        if not decision.allowed:
            raise RateLimited(decision.retry_after, decision.scope)

    async def _enforce_limits(self, sender: User) -> None:
        decision = await self._limiter.hit(f"send:{sender.id}", self._rules)
        if not decision.allowed:
            raise RateLimited(decision.retry_after, decision.scope)

    # --- commands -------------------------------------------------------

    async def send_to_inbox(self, *, sender: User, recipient: User, text: object) -> OutgoingMessage:
        if sender.is_banned:
            raise UserBanned
        content = self._clean_text(text)
        # Quota first: a rate-limited sender must not even create conversation rows.
        await self._enforce_limits(sender)
        conversation = await self._conversation_service.start_or_resume(
            initiator=sender, recipient=recipient
        )
        message = await self._messages.create(
            conversation_id=conversation.id,
            sender_user_id=sender.id,
            recipient_user_id=recipient.id,
            sender_role=SenderRole.INITIATOR,
            content=content,
            message_type=MessageType.TEXT,
        )
        return OutgoingMessage(
            message=message,
            conversation=conversation,
            recipient_telegram_id=recipient.telegram_user_id,
            recipient_notifications=recipient.notifications_enabled,
            is_reply=False,
        )

    async def reply(self, *, sender: User, source_public_id: str, text: object) -> OutgoingMessage:
        if sender.is_banned:
            raise UserBanned
        source = await self.get_authorized_message(user=sender, public_id=source_public_id)
        content = self._clean_text(text)

        conversation = await self._conversations.get_by_id(source.conversation_id)
        if conversation is None:
            raise ConversationUnavailable
        await self._conversation_service.ensure_writable(conversation, sender=sender)

        recipient = await self._users.get_by_id(source.sender_user_id)
        if recipient is None or recipient.is_banned:
            raise ConversationUnavailable

        await self._enforce_limits(sender)
        role = SenderRole(source.sender_role).opposite
        message = await self._messages.create(
            conversation_id=conversation.id,
            sender_user_id=sender.id,
            recipient_user_id=recipient.id,
            sender_role=role,
            content=content,
            message_type=MessageType.TEXT,
        )
        return OutgoingMessage(
            message=message,
            conversation=conversation,
            recipient_telegram_id=recipient.telegram_user_id,
            recipient_notifications=recipient.notifications_enabled,
            is_reply=True,
        )

    # --- authorization --------------------------------------------------

    async def get_authorized_message(self, *, user: User, public_id: object) -> Message:
        """Resolve an opaque message reference **for its recipient only**.

        This is the single choke point that defeats IDOR: callback data is never
        trusted, and a user who is not the recipient gets the same error as if
        the message did not exist.
        """
        if not is_valid_public_ref(public_id):
            raise NotAuthorized
        message = await self._messages.get_by_public_id(str(public_id))
        if message is None or message.deleted_at is not None:
            raise NotAuthorized
        if message.recipient_user_id != user.id:
            raise NotAuthorized
        if message.moderation_status == ModerationStatus.REMOVED:
            raise NotAuthorized
        return message

    async def mark_delivered(self, message: Message, telegram_message_id: int | None) -> None:
        await self._messages.mark_delivery(
            message, DeliveryStatus.DELIVERED, telegram_message_id=telegram_message_id
        )

    async def mark_undeliverable(self, message: Message, *, unreachable: bool = False) -> None:
        await self._messages.mark_delivery(
            message, DeliveryStatus.UNREACHABLE if unreachable else DeliveryStatus.FAILED
        )

    async def delete_for_recipient(self, *, user: User, public_id: str) -> Message:
        message = await self.get_authorized_message(user=user, public_id=public_id)
        return await self._messages.soft_delete(message)

    async def list_inbox(self, *, user: User, limit: int | None = None, offset: int = 0) -> list[Message]:
        return await self._messages.list_inbox(
            user.id, limit=limit or self._settings.inbox_page_size, offset=offset
        )
