"""Deep-link resolution must not leak whether an inbox exists."""

from __future__ import annotations

import pytest

from app.services.container import Services
from app.services.errors import InboxNotFound, SelfMessageError


async def test_valid_token_resolves_to_owner(services: Services, alice, bob) -> None:
    resolved = await services.users.resolve_inbox(alice.public_token, viewer=bob)
    assert resolved.id == alice.id


@pytest.mark.parametrize(
    "payload",
    ["", "short", "a" * 128, "has space", "drop;table", None, 12345, {"token": "x"}],
)
async def test_malformed_payloads_are_rejected(services: Services, bob, payload) -> None:
    with pytest.raises(InboxNotFound):
        await services.users.resolve_inbox(payload, viewer=bob)


async def test_unknown_token_is_indistinguishable_from_banned_owner(
    services: Services, alice, bob
) -> None:
    with pytest.raises(InboxNotFound):
        await services.users.resolve_inbox("Zz09-_Zz09-_Zz09", viewer=bob)

    alice.is_banned = True
    with pytest.raises(InboxNotFound):
        await services.users.resolve_inbox(alice.public_token, viewer=bob)


async def test_own_link_is_detected(services: Services, alice) -> None:
    with pytest.raises(SelfMessageError):
        await services.users.resolve_inbox(alice.public_token, viewer=alice)
