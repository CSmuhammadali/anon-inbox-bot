from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import generate_public_id
from app.db.models import DeliveryStatus, Message, MessageType, ModerationStatus


class MessageRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, message_id: int) -> Message | None:
        return await self._session.get(Message, message_id)

    async def get_by_public_id(self, public_id: str) -> Message | None:
        stmt = select(Message).where(Message.public_id == public_id)
        return await self._session.scalar(stmt)

    async def create(
        self,
        *,
        conversation_id: int,
        sender_user_id: int,
        recipient_user_id: int,
        sender_role: str,
        content: str | None,
        message_type: MessageType = MessageType.TEXT,
        file_id: str | None = None,
    ) -> Message:
        message = Message(
            public_id=generate_public_id(),
            conversation_id=conversation_id,
            sender_user_id=sender_user_id,
            recipient_user_id=recipient_user_id,
            sender_role=sender_role,
            message_type=message_type,
            content=content,
            file_id=file_id,
            delivery_status=DeliveryStatus.PENDING,
            moderation_status=ModerationStatus.CLEAN,
        )
        self._session.add(message)
        await self._session.flush()
        return message

    async def mark_delivery(
        self, message: Message, status: DeliveryStatus, *, telegram_message_id: int | None = None
    ) -> Message:
        message.delivery_status = status
        if telegram_message_id is not None:
            message.telegram_message_id = telegram_message_id
        await self._session.flush()
        return message

    async def mark_moderation(self, message: Message, status: ModerationStatus) -> Message:
        message.moderation_status = status
        await self._session.flush()
        return message

    async def soft_delete(self, message: Message) -> Message:
        message.deleted_at = datetime.now(tz=UTC)
        await self._session.flush()
        return message

    async def list_inbox(self, recipient_user_id: int, *, limit: int = 10, offset: int = 0) -> list[Message]:
        stmt = (
            select(Message)
            .where(
                Message.recipient_user_id == recipient_user_id,
                Message.deleted_at.is_(None),
                Message.moderation_status != ModerationStatus.REMOVED,
            )
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self._session.scalars(stmt))

    async def list_by_user(self, user_id: int, *, limit: int = 20, offset: int = 0) -> list[Message]:
        """Admin-only: every message a user sent or received, either direction.

        Unlike list_inbox, this ignores deleted_at/moderation_status filters on
        purpose — an admin auditing a user should see the raw record, not the
        user-facing view.
        """
        stmt = (
            select(Message)
            .where(or_(Message.sender_user_id == user_id, Message.recipient_user_id == user_id))
            .order_by(Message.created_at.desc(), Message.id.desc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self._session.scalars(stmt))

    async def count(self, *, recipient_user_id: int | None = None) -> int:
        stmt = select(func.count(Message.id))
        if recipient_user_id is not None:
            stmt = stmt.where(
                Message.recipient_user_id == recipient_user_id, Message.deleted_at.is_(None)
            )
        return int(await self._session.scalar(stmt) or 0)

    async def count_since(self, since: datetime) -> int:
        stmt = select(func.count(Message.id)).where(Message.created_at >= since)
        return int(await self._session.scalar(stmt) or 0)
