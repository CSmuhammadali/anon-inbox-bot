from __future__ import annotations

from sqlalchemy import BigInteger, Boolean, String, false, true
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, IdMixin, TimestampMixin


class User(IdMixin, TimestampMixin, Base):
    """A Telegram user with a personal anonymous inbox.

    ``public_token`` is the only identifier ever shown publicly; the Telegram id
    is internal and must never reach another user's screen.
    """

    __tablename__ = "users"

    telegram_user_id: Mapped[int] = mapped_column(BigInteger, unique=True, nullable=False, index=True)
    #: cached for rendering "send a message to @username"; refreshed on every update
    username: Mapped[str | None] = mapped_column(String(64), nullable=True)
    #: cached display name, refreshed on every update — admin-only visibility
    first_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    last_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    public_token: Mapped[str] = mapped_column(String(64), unique=True, nullable=False, index=True)

    is_banned: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=false())
    ban_reason: Mapped[str | None] = mapped_column(String(255), nullable=True)

    inbox_open: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=true())
    notifications_enabled: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=true()
    )

    def __repr__(self) -> str:  # pragma: no cover - debugging helper
        return f"<User id={self.id} banned={self.is_banned}>"
