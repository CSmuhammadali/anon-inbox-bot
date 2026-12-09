"""Domain errors.

Handlers translate these into friendly Telegram messages; nothing here ever
carries an internal identifier or another user's data.
"""

from __future__ import annotations


class DomainError(Exception):
    """Base class for expected, user-facing failures."""

    code = "domain_error"


class InboxNotFound(DomainError):
    """Unknown/expired token. Deliberately indistinguishable from 'closed'."""

    code = "inbox_not_found"


class InboxUnavailable(DomainError):
    """Inbox exists but is not accepting messages (closed, banned owner, blocked)."""

    code = "inbox_unavailable"


class SelfMessageError(DomainError):
    code = "self_message"


class UserBanned(DomainError):
    code = "user_banned"


class ConversationUnavailable(DomainError):
    code = "conversation_unavailable"


class NotAuthorized(DomainError):
    """The acting user does not own the referenced object (IDOR attempt)."""

    code = "not_authorized"


class InvalidPayload(DomainError):
    code = "invalid_payload"


class MessageTooLong(DomainError):
    code = "message_too_long"

    def __init__(self, limit: int) -> None:
        super().__init__(f"message longer than {limit} characters")
        self.limit = limit


class RateLimited(DomainError):
    code = "rate_limited"

    def __init__(self, retry_after: int, scope: str = "") -> None:
        super().__init__(f"rate limited for {retry_after}s")
        self.retry_after = retry_after
        self.scope = scope


class DuplicateReport(DomainError):
    code = "duplicate_report"
