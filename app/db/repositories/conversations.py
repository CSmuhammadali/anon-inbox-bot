from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import generate_public_id
from app.db.models import Conversation, ConversationStatus


class ConversationRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_id(self, conversation_id: int) -> Conversation | None:
        return await self._session.get(Conversation, conversation_id)

    async def get_by_public_id(self, public_id: str) -> Conversation | None:
        stmt = select(Conversation).where(Conversation.public_id == public_id)
        return await self._session.scalar(stmt)

    async def find_open_between(self, initiator_id: int, recipient_id: int) -> Conversation | None:
        stmt = (
            select(Conversation)
            .where(
                Conversation.initiator_user_id == initiator_id,
                Conversation.recipient_user_id == recipient_id,
                Conversation.status == ConversationStatus.OPEN,
            )
            .order_by(Conversation.id.desc())
            .limit(1)
        )
        return await self._session.scalar(stmt)

    async def create(self, *, initiator_id: int, recipient_id: int) -> Conversation:
        conversation = Conversation(
            public_id=generate_public_id(),
            initiator_user_id=initiator_id,
            recipient_user_id=recipient_id,
            status=ConversationStatus.OPEN,
        )
        self._session.add(conversation)
        try:
            await self._session.flush()
        except IntegrityError:
            await self._session.rollback()
            raise
        return conversation

    async def set_status(self, conversation: Conversation, status: ConversationStatus) -> Conversation:
        conversation.status = status
        await self._session.flush()
        return conversation

    async def count(self, *, status: ConversationStatus | None = None) -> int:
        stmt = select(func.count(Conversation.id))
        if status is not None:
            stmt = stmt.where(Conversation.status == status)
        return int(await self._session.scalar(stmt) or 0)
