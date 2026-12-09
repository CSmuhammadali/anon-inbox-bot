"""Domain enums.

Stored as short strings rather than native PostgreSQL enum types: new values can
be introduced without a type-altering migration, and the schema stays portable.
"""

from __future__ import annotations

from enum import StrEnum


class ConversationStatus(StrEnum):
    OPEN = "open"
    BLOCKED = "blocked"
    CLOSED = "closed"


class SenderRole(StrEnum):
    #: the anonymous visitor who opened someone's inbox link
    INITIATOR = "initiator"
    #: the owner of the inbox replying back
    RECIPIENT = "recipient"

    @property
    def opposite(self) -> SenderRole:
        return SenderRole.RECIPIENT if self is SenderRole.INITIATOR else SenderRole.INITIATOR


class MessageType(StrEnum):
    TEXT = "text"
    PHOTO = "photo"
    VIDEO = "video"
    VOICE = "voice"
    DOCUMENT = "document"
    STICKER = "sticker"


class DeliveryStatus(StrEnum):
    PENDING = "pending"
    DELIVERED = "delivered"
    FAILED = "failed"
    #: recipient has the bot blocked / account deleted
    UNREACHABLE = "unreachable"


class ModerationStatus(StrEnum):
    CLEAN = "clean"
    REPORTED = "reported"
    REMOVED = "removed"


class ReportStatus(StrEnum):
    PENDING = "pending"
    REVIEWED = "reviewed"
    DISMISSED = "dismissed"
    ACTIONED = "actioned"
