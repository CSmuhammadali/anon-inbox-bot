from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from app.db.models import ConversationStatus, ReportStatus
from app.db.repositories import (
    ConversationRepository,
    MessageRepository,
    ReportRepository,
    UserRepository,
)


@dataclass(frozen=True, slots=True)
class BotStats:
    users_total: int
    users_banned: int
    conversations_total: int
    conversations_open: int
    messages_total: int
    messages_last_24h: int
    reports_pending: int


class StatsService:
    def __init__(
        self,
        *,
        users: UserRepository,
        conversations: ConversationRepository,
        messages: MessageRepository,
        reports: ReportRepository,
    ) -> None:
        self._users = users
        self._conversations = conversations
        self._messages = messages
        self._reports = reports

    async def collect(self) -> BotStats:
        since = datetime.now(tz=UTC) - timedelta(hours=24)
        return BotStats(
            users_total=await self._users.count(),
            users_banned=await self._users.count(banned=True),
            conversations_total=await self._conversations.count(),
            conversations_open=await self._conversations.count(status=ConversationStatus.OPEN),
            messages_total=await self._messages.count(),
            messages_last_24h=await self._messages.count_since(since),
            reports_pending=await self._reports.count(status=ReportStatus.PENDING),
        )
