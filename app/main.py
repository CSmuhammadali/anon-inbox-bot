"""Composition root: wires configuration, storage, middlewares and handlers."""

from __future__ import annotations

import asyncio
import contextlib
import logging

from aiogram import Bot, Dispatcher
from aiogram.client.default import DefaultBotProperties
from aiogram.enums import ParseMode
from aiogram.fsm.storage.base import BaseStorage
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import BotCommand

from app.bot.delivery import DeliveryService
from app.bot.handlers import build_router, errors
from app.bot.middlewares import (
    DatabaseMiddleware,
    IdempotencyMiddleware,
    LoggingMiddleware,
    ThrottlingMiddleware,
    UserContextMiddleware,
)
from app.core.config import Settings, get_settings
from app.core.logging import setup_logging
from app.db.session import build_engine, build_sessionmaker
from app.services.rate_limit import (
    InMemoryIdempotencyGuard,
    InMemoryRateLimiter,
    RedisIdempotencyGuard,
    RedisRateLimiter,
)

logger = logging.getLogger("bot.main")

COMMANDS = [
    BotCommand(command="start", description="Main menu"),
    BotCommand(command="link", description="My anonymous link"),
    BotCommand(command="messages", description="My inbox"),
    BotCommand(command="settings", description="Settings"),
    BotCommand(command="help", description="How it works"),
    BotCommand(command="cancel", description="Cancel current action"),
]


def _build_redis(settings: Settings):
    if not settings.redis_url:
        return None
    from redis.asyncio import Redis

    return Redis.from_url(settings.redis_url, encoding="utf-8", decode_responses=True)


def build_dispatcher(
    *,
    settings: Settings,
    sessionmaker,
    limiter,
    guard,
    storage: BaseStorage,
    redis=None,
) -> Dispatcher:
    dispatcher = Dispatcher(storage=storage, settings=settings, redis=redis)

    # Outer middlewares run for every update, in this order.
    dispatcher.update.outer_middleware(LoggingMiddleware())
    dispatcher.update.outer_middleware(IdempotencyMiddleware(guard))
    dispatcher.update.outer_middleware(DatabaseMiddleware(sessionmaker, settings, limiter))
    dispatcher.update.outer_middleware(UserContextMiddleware())

    throttling = ThrottlingMiddleware(settings.flood_interval_seconds)
    dispatcher.message.middleware(throttling)
    dispatcher.callback_query.middleware(throttling)

    dispatcher.include_router(errors.router)
    dispatcher.include_router(build_router())
    return dispatcher


async def run() -> None:
    settings = get_settings()
    setup_logging(settings.log_level, json_output=settings.is_production)

    if not settings.bot_token:
        raise SystemExit("BOT_TOKEN is not configured")

    engine = build_engine(settings)
    sessionmaker = build_sessionmaker(engine)
    redis = _build_redis(settings)

    if redis is not None:
        from aiogram.fsm.storage.redis import RedisStorage

        storage: BaseStorage = RedisStorage(redis=redis)
        limiter = RedisRateLimiter(redis)
        guard = RedisIdempotencyGuard(redis, ttl_seconds=settings.idempotency_ttl_seconds)
        logger.info("using redis for fsm, rate limiting and idempotency")
    else:
        storage = MemoryStorage()
        limiter = InMemoryRateLimiter()
        guard = InMemoryIdempotencyGuard(ttl_seconds=settings.idempotency_ttl_seconds)
        logger.warning("redis is not configured: falling back to in-process state (single worker only)")

    bot = Bot(settings.bot_token, default=DefaultBotProperties(parse_mode=ParseMode.HTML))
    dispatcher = build_dispatcher(
        settings=settings,
        sessionmaker=sessionmaker,
        limiter=limiter,
        guard=guard,
        storage=storage,
        redis=redis,
    )

    try:
        me = await bot.get_me()
        if not settings.bot_username and me.username:
            settings.bot_username = me.username
        logger.info("bot started", extra={"bot_username": settings.bot_username})

        await bot.set_my_commands(COMMANDS)
        await dispatcher.start_polling(
            bot,
            delivery=DeliveryService(bot),
            allowed_updates=dispatcher.resolve_used_update_types(),
        )
    finally:
        await bot.session.close()
        await engine.dispose()
        if redis is not None:
            with contextlib.suppress(Exception):
                await redis.aclose()
        logger.info("bot stopped")


def main() -> None:
    with contextlib.suppress(KeyboardInterrupt, SystemExit):
        asyncio.run(run())


if __name__ == "__main__":
    main()
