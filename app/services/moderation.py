from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

from app.core.config import Settings
from app.core.security import is_valid_public_ref, mask
from app.db.models import Message, ModerationStatus, Report, ReportStatus, User
from app.db.repositories import (
    ConversationRepository,
    MessageRepository,
    ReportRepository,
    UserRepository,
)
from app.services.conversations import ConversationService
from app.services.errors import ConversationUnavailable, DuplicateReport, InvalidPayload, NotAuthorized
from app.services.messages import MessageService


@dataclass(frozen=True, slots=True)
class ReportCard:
    """Moderator-facing view of a report.

    Contains the reported content (moderation would be impossible otherwise) but
    no Telegram identity: offenders are shown as masked internal references and
    acted upon through the report's own opaque id.
    """

    public_id: str
    conversation_ref: str
    reason: str | None
    content: str | None
    created_at: datetime
    offender_ref: str
    offender_banned: bool


@dataclass(frozen=True, slots=True)
class DMCard:
    """Admin-only, unmasked view of a single message for full-transcript auditing."""

    public_id: str
    direction: str  # "sent" or "received", relative to the audited user
    counterpart_token: str | None
    content: str | None
    message_type: str
    created_at: datetime
    deleted: bool


class ModerationService:
    def __init__(
        self,
        *,
        reports: ReportRepository,
        messages: MessageRepository,
        conversations: ConversationRepository,
        users: UserRepository,
        message_service: MessageService,
        conversation_service: ConversationService,
        settings: Settings,
    ) -> None:
        self._reports = reports
        self._messages = messages
        self._conversations = conversations
        self._users = users
        self._message_service = message_service
        self._conversation_service = conversation_service
        self._settings = settings

    # --- user side ------------------------------------------------------

    async def report_message(self, *, user: User, message_public_id: str, reason: object) -> Report:
        message = await self._message_service.get_authorized_message(
            user=user, public_id=message_public_id
        )
        if reason is not None and not isinstance(reason, str):
            raise InvalidPayload
        cleaned = (reason or "").strip()[: self._settings.max_report_reason_length] or None

        if await self._reports.find_by_message_and_reporter(message.id, user.id) is not None:
            raise DuplicateReport

        report = await self._reports.create(
            message_id=message.id,
            conversation_id=message.conversation_id,
            reporter_user_id=user.id,
            reported_user_id=message.sender_user_id,
            reason=cleaned,
        )
        await self._messages.mark_moderation(message, ModerationStatus.REPORTED)
        return report

    async def block_from_message(self, *, user: User, message_public_id: str) -> Message:
        """Block the (still anonymous) counterpart of a received message."""
        message = await self._message_service.get_authorized_message(
            user=user, public_id=message_public_id
        )
        conversation = await self._conversations.get_by_id(message.conversation_id)
        if conversation is None:
            raise ConversationUnavailable
        await self._conversation_service.block(conversation, actor=user)
        return message

    # --- admin side -----------------------------------------------------

    async def pending_reports(self, *, limit: int = 5, offset: int = 0) -> list[ReportCard]:
        cards: list[ReportCard] = []
        reports = await self._reports.list_by_status(ReportStatus.PENDING, limit=limit, offset=offset)
        for report in reports:
            conversation = await self._conversations.get_by_id(report.conversation_id)
            offender = await self._users.get_by_id(report.reported_user_id)
            message = (
                await self._messages.get_by_id(report.message_id)
                if report.message_id is not None
                else None
            )
            cards.append(
                ReportCard(
                    public_id=report.public_id,
                    conversation_ref=conversation.public_id if conversation is not None else "—",
                    reason=report.reason,
                    content=message.content if message is not None else None,
                    created_at=report.created_at,
                    offender_ref=f"u{mask(report.reported_user_id, keep=1)}",
                    offender_banned=bool(offender is not None and offender.is_banned),
                )
            )
        return cards

    async def resolve_report(self, *, moderator: User, report_public_id: object, action: str) -> Report:
        if not is_valid_public_ref(report_public_id):
            raise NotAuthorized
        report = await self._reports.get_by_public_id(str(report_public_id))
        if report is None:
            raise NotAuthorized

        if action == "ban":
            offender = await self._users.get_by_id(report.reported_user_id)
            if offender is not None:
                await self._users.set_banned(offender, banned=True, reason=f"report:{report.public_id}")
            if report.message_id is not None:
                message = await self._messages.get_by_id(report.message_id)
                if message is not None:
                    await self._messages.mark_moderation(message, ModerationStatus.REMOVED)
            status = ReportStatus.ACTIONED
        elif action == "dismiss":
            status = ReportStatus.DISMISSED
        else:
            status = ReportStatus.REVIEWED
        return await self._reports.resolve(report, status=status, resolved_by_user_id=moderator.id)

    async def ban(self, *, moderator: User, user_ref: object, reason: str | None = None) -> User | None:
        """Admin ban by public token (the only user handle the panel exposes)."""
        del moderator
        if not is_valid_public_ref(user_ref):
            raise NotAuthorized
        target = await self._users.get_by_public_token(str(user_ref))
        if target is None:
            return None
        return await self._users.set_banned(target, banned=True, reason=reason or "admin")

    async def list_banned(self, *, limit: int = 10, offset: int = 0) -> list[User]:
        return await self._users.list_banned(limit=limit, offset=offset)

    async def unban(self, *, moderator: User, user_ref: object) -> User | None:
        """Admin unban by public token (shown masked in the admin UI)."""
        del moderator
        if not is_valid_public_ref(user_ref):
            raise NotAuthorized
        target = await self._users.get_by_public_token(str(user_ref))
        if target is None:
            return None
        return await self._users.set_banned(target, banned=False)

    async def view_user_messages(
        self, *, moderator: User, user_ref: object, limit: int = 20, offset: int = 0
    ) -> tuple[User, list[DMCard]] | None:
        """Admin-only: full, unmasked transcript for one user, both directions.

        This deliberately breaks the anonymity guarantee the rest of the bot
        enforces. It exists for operator debugging on a project the operator
        controls; it must never be reachable by anyone outside ADMIN_IDS, and
        should not be shipped against real users without disclosing it to them
        (privacy policy / consent), since it lets an admin read private DMs.
        """
        del moderator
        if not is_valid_public_ref(user_ref):
            raise NotAuthorized
        target = await self._users.get_by_public_token(str(user_ref))
        if target is None:
            return None

        messages = await self._messages.list_by_user(target.id, limit=limit, offset=offset)
        cards: list[DMCard] = []
        for message in messages:
            direction = "sent" if message.sender_user_id == target.id else "received"
            counterpart_id = (
                message.recipient_user_id if direction == "sent" else message.sender_user_id
            )
            counterpart = await self._users.get_by_id(counterpart_id)
            cards.append(
                DMCard(
                    public_id=message.public_id,
                    direction=direction,
                    counterpart_token=counterpart.public_token if counterpart is not None else None,
                    content=message.content,
                    message_type=str(message.message_type),
                    created_at=message.created_at,
                    deleted=message.deleted_at is not None,
                )
            )
        return target, cards
