"""Middleware behaviour: unit of work, ban enforcement, flood control."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
from aiogram.types import CallbackQuery, Message, Update

from app.bot.middlewares import DatabaseMiddleware, ThrottlingMiddleware, UserContextMiddleware
from app.db.repositories import UserRepository
from app.services.container import Services


async def test_database_middleware_commits_on_success(sessions, settings, limiter) -> None:
    middleware = DatabaseMiddleware(sessions, settings, limiter)

    async def handler(event, data):
        services: Services = data["services"]
        await services.users.get_or_register(telegram_user_id=4242, username="ok")
        return "done"

    assert await middleware(handler, MagicMock(spec=Update), {}) == "done"

    async with sessions() as check:
        assert await UserRepository(check).get_by_telegram_id(4242) is not None


async def test_database_middleware_rolls_back_on_error(sessions, settings, limiter) -> None:
    middleware = DatabaseMiddleware(sessions, settings, limiter)

    async def handler(event, data):
        services: Services = data["services"]
        await services.users.get_or_register(telegram_user_id=5252, username="boom")
        raise RuntimeError("handler exploded")

    with pytest.raises(RuntimeError):
        await middleware(handler, MagicMock(spec=Update), {})

    async with sessions() as check:
        assert await UserRepository(check).get_by_telegram_id(5252) is None


async def test_user_context_registers_and_injects_user(services: Services) -> None:
    middleware = UserContextMiddleware()
    inner = MagicMock(spec=Message)
    inner.answer = AsyncMock()
    update = MagicMock(spec=Update)
    update.event = inner
    seen: dict = {}

    async def handler(event, data):
        seen.update(data)
        return "ok"

    data = {
        "services": services,
        "event_from_user": MagicMock(
            id=8888, is_bot=False, username="newbie", first_name="New", last_name=None
        ),
    }
    assert await middleware(handler, update, data) == "ok"
    assert seen["user"].telegram_user_id == 8888


async def test_banned_user_is_stopped_before_handlers(services: Services, bob) -> None:
    await services.session.commit()
    bob.is_banned = True
    await services.session.commit()

    middleware = UserContextMiddleware()
    inner = MagicMock(spec=Message)
    inner.answer = AsyncMock()
    update = MagicMock(spec=Update)
    update.event = inner
    handler = AsyncMock(return_value="should not run")

    result = await middleware(
        handler,
        update,
        {
            "services": services,
            "event_from_user": MagicMock(
                id=bob.telegram_user_id, is_bot=False, username="bob", first_name="Bob", last_name=None
            ),
        },
    )
    assert result is None
    handler.assert_not_awaited()
    inner.answer.assert_awaited()


async def test_throttling_drops_rapid_repeats(clock) -> None:
    middleware = ThrottlingMiddleware(interval_seconds=1.0, clock=clock)
    handler = AsyncMock(return_value="ok")
    callback = MagicMock(spec=CallbackQuery)
    callback.answer = AsyncMock()
    data = {"event_from_user": MagicMock(id=1)}

    assert await middleware(handler, callback, data) == "ok"
    assert await middleware(handler, callback, data) is None
    clock.advance(1.5)
    assert await middleware(handler, callback, data) == "ok"
    assert handler.await_count == 2
