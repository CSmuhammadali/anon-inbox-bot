from __future__ import annotations

from datetime import datetime

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import PK, Base, IdMixin


class Block(IdMixin, Base):
    """``blocker`` refuses further messages from ``blocked``.

    Internal only: neither side learns the other's identity, but a blocked
    sender can no longer open a new conversation with the same recipient.
    """

    __tablename__ = "blocks"
    __table_args__ = (
        UniqueConstraint("blocker_user_id", "blocked_user_id", name="uq_blocks_pair"),
        CheckConstraint("blocker_user_id <> blocked_user_id", name="ck_blocks_distinct_parties"),
    )

    blocker_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    blocked_user_id: Mapped[int] = mapped_column(
        PK, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
