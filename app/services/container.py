"""Per-update dependency container.

Built once per Telegram update by the database middleware and injected into
handlers, so handlers never construct repositories or sessions themselves.
"""

from __future__ import annotations

from dataclasses import dataclass

from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.db.repositories import (
    BlockRepository,
    ConversationRepository,
    MessageRepository,
    ReportRepository,
    UserRepository,
)
from app.services.conversations import ConversationService
from app.services.messages import MessageService
from app.services.moderation import ModerationService
from app.services.rate_limit import RateLimiter, rules_from_settings
from app.services.stats import StatsService
from app.services.users import UserService


@dataclass(slots=True)
class Services:
    session: AsyncSession
    settings: Settings
    users: UserService
    conversations: ConversationService
    messages: MessageService
    moderation: ModerationService
    stats: StatsService

    async def commit(self) -> None:
        await self.session.commit()


def build_services(*, session: AsyncSession, settings: Settings, limiter: RateLimiter) -> Services:
    user_repo = UserRepository(session)
    conversation_repo = ConversationRepository(session)
    message_repo = MessageRepository(session)
    report_repo = ReportRepository(session)
    block_repo = BlockRepository(session)

    conversation_service = ConversationService(conversation_repo, block_repo)
    user_service = UserService(user_repo, settings)
    message_service = MessageService(
        messages=message_repo,
        conversations=conversation_repo,
        users=user_repo,
        conversation_service=conversation_service,
        limiter=limiter,
        limit_rules=rules_from_settings(settings),
        settings=settings,
    )
    moderation_service = ModerationService(
        reports=report_repo,
        messages=message_repo,
        conversations=conversation_repo,
        users=user_repo,
        message_service=message_service,
        conversation_service=conversation_service,
        settings=settings,
    )
    stats_service = StatsService(
        users=user_repo,
        conversations=conversation_repo,
        messages=message_repo,
        reports=report_repo,
    )
    return Services(
        session=session,
        settings=settings,
        users=user_service,
        conversations=conversation_service,
        messages=message_service,
        moderation=moderation_service,
        stats=stats_service,
    )
