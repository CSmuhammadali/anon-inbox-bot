"""Duplicate update protection."""

from __future__ import annotations

from app.bot.middlewares import IdempotencyMiddleware
from app.services.rate_limit import InMemoryIdempotencyGuard


class FakeUpdate:
    def __init__(self, update_id: int) -> None:
        self.update_id = update_id


async def test_guard_reports_repeat_keys(clock) -> None:
    guard = InMemoryIdempotencyGuard(ttl_seconds=60, clock=clock)
    assert await guard.seen("update:1") is False
    assert await guard.seen("update:1") is True
    assert await guard.seen("update:2") is False


async def test_guard_forgets_after_ttl(clock) -> None:
    guard = InMemoryIdempotencyGuard(ttl_seconds=60, clock=clock)
    assert await guard.seen("update:1") is False
    clock.advance(61)
    assert await guard.seen("update:1") is False


async def test_middleware_drops_duplicate_updates(clock) -> None:
    middleware = IdempotencyMiddleware(InMemoryIdempotencyGuard(ttl_seconds=60, clock=clock))
    calls: list[int] = []

    async def handler(event, data):
        calls.append(event.update_id)
        return "handled"

    update = FakeUpdate(update_id=99)
    assert await middleware(handler, update, {}) == "handled"
    assert await middleware(handler, update, {}) is None
    assert calls == [99]
