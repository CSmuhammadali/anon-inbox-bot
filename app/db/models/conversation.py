from __future__ import annotations

from sqlalchemy import CheckConstraint, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK, Base, IdMixin, TimestampMixin
from app.db.models.enums import ConversationStatus


class Conversation(IdMixin, TimestampMixin, Base):
    """An anonymous thread between an initiator and an inbox owner.

    The database knows both sides; the participants never do. Several
    conversations may exist between the same pair (e.g. after one is blocked).
    """

    __tablename__ = "conversations"
    __table_args__ = (
        CheckConstraint("initiator_user_id <> recipient_user_id", name="ck_conversations_distinct_parties"),
        Index("ix_conversations_recipient_status", "recipient_user_id", "status"),
        Index("ix_conversations_pair_status", "initiator_user_id", "recipient_user_id", "status"),
    )

    public_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    initiator_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ConversationStatus.OPEN, server_default=ConversationStatus.OPEN
    )

    def role_of(self, user_id: int) -> str | None:
        if user_id == self.initiator_user_id:
            return "initiator"
        if user_id == self.recipient_user_id:
            return "recipient"
        return None

    def other_party(self, user_id: int) -> int | None:
        if user_id == self.initiator_user_id:
            return self.recipient_user_id
        if user_id == self.recipient_user_id:
            return self.initiator_user_id
        return None
