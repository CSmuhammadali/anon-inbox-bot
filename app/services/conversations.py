from __future__ import annotations

from app.db.models import Conversation, ConversationStatus, User
from app.db.repositories import BlockRepository, ConversationRepository
from app.services.errors import ConversationUnavailable, InboxUnavailable, SelfMessageError


class ConversationService:
    def __init__(self, repo: ConversationRepository, blocks: BlockRepository) -> None:
        self._repo = repo
        self._blocks = blocks

    async def start_or_resume(self, *, initiator: User, recipient: User) -> Conversation:
        if initiator.id == recipient.id:
            raise SelfMessageError
        if not recipient.inbox_open or recipient.is_banned:
            raise InboxUnavailable
        if await self._blocks.exists(blocker_user_id=recipient.id, blocked_user_id=initiator.id):
            # Deliberately identical to any other "unavailable" state: a blocked
            # sender must not learn that they were blocked.
            raise InboxUnavailable

        conversation = await self._repo.find_open_between(initiator.id, recipient.id)
        if conversation is None:
            conversation = await self._repo.create(initiator_id=initiator.id, recipient_id=recipient.id)
        return conversation

    async def ensure_writable(self, conversation: Conversation, *, sender: User) -> Conversation:
        if conversation.role_of(sender.id) is None:
            raise ConversationUnavailable
        if conversation.status != ConversationStatus.OPEN:
            raise ConversationUnavailable
        return conversation

    async def block(self, conversation: Conversation, *, actor: User) -> Conversation:
        other = conversation.other_party(actor.id)
        if other is None:
            raise ConversationUnavailable
        await self._blocks.add(blocker_user_id=actor.id, blocked_user_id=other)
        return await self._repo.set_status(conversation, ConversationStatus.BLOCKED)

    async def close(self, conversation: Conversation) -> Conversation:
        return await self._repo.set_status(conversation, ConversationStatus.CLOSED)
