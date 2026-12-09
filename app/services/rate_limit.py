"""Configurable rate limiting with a Redis backend and an in-process fallback.

Fixed windows are used on purpose: they are cheap (one INCR per window), they
cannot be bypassed by a client, and the limits are expressed in the same units
operators think in (per minute / hour / day).
"""

from __future__ import annotations

import time
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Protocol

from app.core.config import Settings


@dataclass(frozen=True, slots=True)
class LimitRule:
    name: str
    limit: int
    window_seconds: int


@dataclass(frozen=True, slots=True)
class RateLimitDecision:
    allowed: bool
    retry_after: int = 0
    scope: str = ""


def rules_from_settings(settings: Settings) -> tuple[LimitRule, ...]:
    return (
        LimitRule("minute", settings.rate_limit_per_minute, 60),
        LimitRule("hour", settings.rate_limit_per_hour, 3600),
        LimitRule("day", settings.rate_limit_per_day, 86400),
    )


class RateLimiter(Protocol):
    async def hit(self, key: str, rules: Sequence[LimitRule]) -> RateLimitDecision: ...


class InMemoryRateLimiter:
    """Fallback limiter. Single-process only; fine for dev and tests."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self._clock = clock
        self._counters: dict[tuple[str, str, int], int] = {}

    async def hit(self, key: str, rules: Sequence[LimitRule]) -> RateLimitDecision:
        now = self._clock()
        self._evict(now, rules)
        for rule in rules:
            if rule.limit <= 0:
                continue
            window = int(now // rule.window_seconds)
            counter_key = (key, rule.name, window)
            count = self._counters.get(counter_key, 0) + 1
            self._counters[counter_key] = count
            if count > rule.limit:
                retry_after = int((window + 1) * rule.window_seconds - now) + 1
                return RateLimitDecision(False, retry_after=retry_after, scope=rule.name)
        return RateLimitDecision(True)

    def _evict(self, now: float, rules: Sequence[LimitRule]) -> None:
        if len(self._counters) < 10_000:
            return
        windows = {rule.name: int(now // rule.window_seconds) for rule in rules}
        self._counters = {
            key: value for key, value in self._counters.items() if windows.get(key[1], key[2]) == key[2]
        }


class RedisRateLimiter:
    """Shared limiter: correct across multiple bot workers."""

    def __init__(self, redis, namespace: str = "rl") -> None:  # redis.asyncio.Redis
        self._redis = redis
        self._ns = namespace

    async def hit(self, key: str, rules: Sequence[LimitRule]) -> RateLimitDecision:
        now = time.time()
        pipe = self._redis.pipeline()
        active = [rule for rule in rules if rule.limit > 0]
        for rule in active:
            window = int(now // rule.window_seconds)
            redis_key = f"{self._ns}:{key}:{rule.name}:{window}"
            pipe.incr(redis_key)
            pipe.expire(redis_key, rule.window_seconds + 5)
        results = await pipe.execute()
        for index, rule in enumerate(active):
            count = int(results[index * 2])
            if count > rule.limit:
                window = int(now // rule.window_seconds)
                retry_after = int((window + 1) * rule.window_seconds - now) + 1
                return RateLimitDecision(False, retry_after=retry_after, scope=rule.name)
        return RateLimitDecision(True)


class InMemoryIdempotencyGuard:
    def __init__(self, ttl_seconds: int = 3600, clock: Callable[[], float] = time.monotonic) -> None:
        self._ttl = ttl_seconds
        self._clock = clock
        self._seen: dict[str, float] = {}

    async def seen(self, key: str) -> bool:
        now = self._clock()
        if len(self._seen) > 50_000:
            self._seen = {k: v for k, v in self._seen.items() if now - v < self._ttl}
        previous = self._seen.get(key)
        if previous is not None and now - previous < self._ttl:
            return True
        self._seen[key] = now
        return False


class RedisIdempotencyGuard:
    def __init__(self, redis, ttl_seconds: int = 3600, namespace: str = "idem") -> None:
        self._redis = redis
        self._ttl = ttl_seconds
        self._ns = namespace

    async def seen(self, key: str) -> bool:
        stored = await self._redis.set(f"{self._ns}:{key}", 1, ex=self._ttl, nx=True)
        return not bool(stored)
