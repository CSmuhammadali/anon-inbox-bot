from __future__ import annotations

from datetime import datetime

from sqlalchemy import BigInteger, DateTime, ForeignKey, Index, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK, Base, IdMixin
from app.db.models.enums import DeliveryStatus, MessageType, ModerationStatus


class Message(IdMixin, Base):
    """A single anonymous message inside a conversation.

    ``file_id`` is unused for the text-only MVP but keeps media support a
    non-breaking addition: Telegram file ids can be re-sent by the bot without
    ever exposing the uploader.
    """

    __tablename__ = "messages"
    __table_args__ = (
        Index("ix_messages_recipient_created", "recipient_user_id", "created_at"),
        Index("ix_messages_conversation_created", "conversation_id", "created_at"),
    )

    public_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    conversation_id: Mapped[int] = mapped_column(
        PK, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recipient_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    sender_role: Mapped[str] = mapped_column(String(16), nullable=False)

    message_type: Mapped[str] = mapped_column(
        String(16), nullable=False, default=MessageType.TEXT, server_default=MessageType.TEXT
    )
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    file_id: Mapped[str | None] = mapped_column(String(256), nullable=True)

    #: id of the message the bot posted in the recipient's chat (for edits/deletes)
    telegram_message_id: Mapped[int | None] = mapped_column(BigInteger, nullable=True)

    delivery_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=DeliveryStatus.PENDING, server_default=DeliveryStatus.PENDING
    )
    moderation_status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ModerationStatus.CLEAN, server_default=ModerationStatus.CLEAN
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
