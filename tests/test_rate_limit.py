"""Rate limiting: configurable, enforced server-side, windowed."""

from __future__ import annotations

import pytest

from app.services.container import Services
from app.services.errors import RateLimited
from app.services.rate_limit import InMemoryRateLimiter, LimitRule, rules_from_settings


async def test_limiter_allows_up_to_the_limit(clock) -> None:
    limiter = InMemoryRateLimiter(clock=clock)
    rules = (LimitRule("minute", 2, 60),)
    assert (await limiter.hit("user:1", rules)).allowed
    assert (await limiter.hit("user:1", rules)).allowed
    decision = await limiter.hit("user:1", rules)
    assert decision.allowed is False
    assert decision.scope == "minute"
    assert decision.retry_after > 0


async def test_limiter_window_resets(clock) -> None:
    limiter = InMemoryRateLimiter(clock=clock)
    rules = (LimitRule("minute", 1, 60),)
    assert (await limiter.hit("user:1", rules)).allowed
    assert (await limiter.hit("user:1", rules)).allowed is False
    clock.advance(61)
    assert (await limiter.hit("user:1", rules)).allowed


async def test_limits_are_per_user(clock) -> None:
    limiter = InMemoryRateLimiter(clock=clock)
    rules = (LimitRule("minute", 1, 60),)
    assert (await limiter.hit("user:1", rules)).allowed
    assert (await limiter.hit("user:2", rules)).allowed


async def test_rules_come_from_configuration(settings) -> None:
    rules = rules_from_settings(settings)
    assert [rule.limit for rule in rules] == [
        settings.rate_limit_per_minute,
        settings.rate_limit_per_hour,
        settings.rate_limit_per_day,
    ]


async def test_sending_is_rate_limited(services: Services, alice, bob, clock) -> None:
    limit = services.settings.rate_limit_per_minute
    for index in range(limit):
        await services.messages.send_to_inbox(sender=bob, recipient=alice, text=f"msg {index}")

    with pytest.raises(RateLimited) as excinfo:
        await services.messages.send_to_inbox(sender=bob, recipient=alice, text="one too many")
    assert excinfo.value.retry_after > 0

    clock.advance(61)
    await services.messages.send_to_inbox(sender=bob, recipient=alice, text="allowed again")


async def test_rate_limit_is_not_shared_between_senders(services: Services, alice, bob, carol) -> None:
    for index in range(services.settings.rate_limit_per_minute):
        await services.messages.send_to_inbox(sender=bob, recipient=alice, text=f"m{index}")
    # carol still has her own quota
    await services.messages.send_to_inbox(sender=carol, recipient=alice, text="hi")


async def test_deeplink_probing_is_throttled(services: Services, alice, bob, clock) -> None:
    """Token brute-forcing is throttled on top of the token's own entropy."""
    allowance = max(10, services.settings.rate_limit_per_minute * 5)
    for _ in range(allowance):
        await services.messages.guard_link_probe(bob)
    with pytest.raises(RateLimited):
        await services.messages.guard_link_probe(bob)
    clock.advance(61)
    await services.messages.guard_link_probe(bob)
