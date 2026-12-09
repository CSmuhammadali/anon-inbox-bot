from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK, Base, IdMixin
from app.db.models.enums import ReportStatus


class Report(IdMixin, Base):
    """An abuse report.

    Holds enough internal context for moderators (message, conversation,
    reporter) while regular users only ever see their own opaque public ids.
    """

    __tablename__ = "reports"
    __table_args__ = (
        UniqueConstraint("message_id", "reporter_user_id", name="uq_reports_message_reporter"),
    )

    public_id: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)
    message_id: Mapped[int | None] = mapped_column(
        PK, ForeignKey("messages.id", ondelete="SET NULL"), nullable=True, index=True
    )
    conversation_id: Mapped[int] = mapped_column(
        PK, ForeignKey("conversations.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reporter_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reported_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ReportStatus.PENDING, server_default=ReportStatus.PENDING
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    resolved_by_user_id: Mapped[int | None] = mapped_column(
        PK, ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
