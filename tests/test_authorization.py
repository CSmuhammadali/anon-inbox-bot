"""IDOR and authorization: opaque references are always re-checked server-side."""

from __future__ import annotations

import pytest

from app.services.container import Services
from app.services.errors import NotAuthorized


async def test_third_party_cannot_open_someone_elses_message(
    services: Services, alice, bob, carol
) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="private")
    with pytest.raises(NotAuthorized):
        await services.messages.get_authorized_message(user=carol, public_id=incoming.message.public_id)


async def test_sender_cannot_act_on_their_own_sent_message(services: Services, alice, bob) -> None:
    """Only the *recipient* of a message may reply to, delete or report it."""
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="private")
    with pytest.raises(NotAuthorized):
        await services.messages.get_authorized_message(user=bob, public_id=incoming.message.public_id)


async def test_third_party_cannot_delete_or_report(services: Services, alice, bob, carol) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="private")
    with pytest.raises(NotAuthorized):
        await services.messages.delete_for_recipient(user=carol, public_id=incoming.message.public_id)
    with pytest.raises(NotAuthorized):
        await services.moderation.report_message(
            user=carol, message_public_id=incoming.message.public_id, reason="mine now"
        )


@pytest.mark.parametrize("ref", ["", "nope", "../../etc/passwd", None, 7, "a" * 200])
async def test_forged_callback_refs_are_rejected(services: Services, alice, ref) -> None:
    with pytest.raises(NotAuthorized):
        await services.messages.get_authorized_message(user=alice, public_id=ref)


async def test_deleted_message_cannot_be_acted_on(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")
    await services.messages.delete_for_recipient(user=alice, public_id=incoming.message.public_id)
    with pytest.raises(NotAuthorized):
        await services.messages.get_authorized_message(user=alice, public_id=incoming.message.public_id)


async def test_reply_requires_ownership(services: Services, alice, bob, carol) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")
    with pytest.raises(NotAuthorized):
        await services.messages.reply(
            sender=carol, source_public_id=incoming.message.public_id, text="hijack"
        )
