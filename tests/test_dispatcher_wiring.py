"""End-to-end wiring check: a real Update travels through the real dispatcher.

Only the Telegram transport is mocked, so this covers middleware order,
dependency injection, filters and routing.
"""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from aiogram import Bot
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import Chat, Message, Update
from aiogram.types import User as TgUser

from app.bot.delivery import DeliveryService
from app.bot.handlers import admin, compose, conversation, errors, fallback, menu, start
from app.db.repositories import UserRepository
from app.main import build_dispatcher
from app.services.rate_limit import InMemoryIdempotencyGuard


@pytest.fixture
def telegram_bot() -> MagicMock:
    # AsyncMock so that `await bot(method)` (how aiogram emits API calls) works.
    bot = AsyncMock(spec=Bot)
    bot.id = 1
    bot.return_value = MagicMock(message_id=1)
    return bot


@pytest_asyncio.fixture
async def dispatcher(sessions, settings, limiter, clock):
    dispatcher = build_dispatcher(
        settings=settings,
        sessionmaker=sessions,
        limiter=limiter,
        guard=InMemoryIdempotencyGuard(ttl_seconds=60, clock=clock),
        storage=MemoryStorage(),
    )
    yield dispatcher
    # Handler routers are module-level singletons (the normal aiogram layout) and
    # may only be attached to one dispatcher, so detach them between tests.
    for module in (start, menu, conversation, compose, admin, fallback, errors):
        module.router._parent_router = None


def make_update(update_id: int, text: str, user_id: int = 4242) -> Update:
    tg_user = TgUser(id=user_id, is_bot=False, first_name="Tester", username="tester")
    message = Message(
        message_id=update_id,
        date=datetime.now(tz=UTC),
        chat=Chat(id=user_id, type="private"),
        from_user=tg_user,
        text=text,
    )
    return Update(update_id=update_id, message=message)


async def test_start_registers_user_and_answers(dispatcher, telegram_bot, sessions) -> None:
    await dispatcher.feed_update(
        telegram_bot, make_update(1, "/start"), delivery=DeliveryService(telegram_bot)
    )

    # the reply went out through the Telegram client
    assert telegram_bot.await_count >= 1

    async with sessions() as check:
        user = await UserRepository(check).get_by_telegram_id(4242)
        assert user is not None
        assert user.public_token


async def test_duplicate_update_is_processed_once(dispatcher, telegram_bot, sessions) -> None:
    update = make_update(7, "/start")
    delivery = DeliveryService(telegram_bot)
    await dispatcher.feed_update(telegram_bot, update, delivery=delivery)
    first_calls = telegram_bot.await_count
    await dispatcher.feed_update(telegram_bot, update, delivery=delivery)
    assert telegram_bot.await_count == first_calls


async def test_admin_panel_is_closed_to_regular_users(dispatcher, telegram_bot, settings) -> None:
    """A non-admin hitting /admin falls through to the generic fallback handler."""
    assert 4242 not in settings.admin_ids
    await dispatcher.feed_update(
        telegram_bot, make_update(3, "/admin"), delivery=DeliveryService(telegram_bot)
    )
    sent = [call.args[0] for call in telegram_bot.await_args_list]
    assert sent, "expected a reply"
    assert all("Admin panel" not in getattr(method, "text", "") for method in sent)
