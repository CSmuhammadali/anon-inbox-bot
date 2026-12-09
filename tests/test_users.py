"""User registration, token generation and settings."""

from __future__ import annotations

import pytest

from app.core.security import is_valid_public_ref
from app.services.container import Services
from app.services.errors import InboxNotFound


async def test_registration_is_idempotent(services: Services) -> None:
    first = await services.users.get_or_register(telegram_user_id=42, username="dave")
    second = await services.users.get_or_register(telegram_user_id=42, username="dave")
    assert first.id == second.id


async def test_username_is_refreshed_on_registration(services: Services) -> None:
    user = await services.users.get_or_register(telegram_user_id=42, username="old")
    refreshed = await services.users.get_or_register(telegram_user_id=42, username="new")
    assert refreshed.id == user.id
    assert refreshed.username == "new"


async def test_tokens_are_unique_and_url_safe(services: Services) -> None:
    tokens = set()
    for telegram_id in range(100, 150):
        user = await services.users.get_or_register(telegram_user_id=telegram_id, username=None)
        assert is_valid_public_ref(user.public_token)
        assert len(user.public_token) >= 16  # >= 96 bits of entropy
        tokens.add(user.public_token)
    assert len(tokens) == 50


async def test_token_does_not_contain_telegram_id(services: Services) -> None:
    user = await services.users.get_or_register(telegram_user_id=987654321, username=None)
    assert "987654321" not in user.public_token
    assert str(user.id) != user.public_token


async def test_rotate_token_invalidates_old_link(services: Services, alice) -> None:
    old_token = alice.public_token
    await services.users.rotate_token(alice)
    assert alice.public_token != old_token

    viewer = await services.users.get_or_register(telegram_user_id=555, username=None)
    with pytest.raises(InboxNotFound):
        await services.users.resolve_inbox(old_token, viewer=viewer)


async def test_settings_toggles(services: Services, alice) -> None:
    await services.users.set_inbox_open(alice, is_open=False)
    await services.users.set_notifications(alice, enabled=False)
    assert alice.inbox_open is False
    assert alice.notifications_enabled is False
