"""Anonymous message creation, conversation threading and replies."""

from __future__ import annotations

import pytest

from app.db.models import ConversationStatus, DeliveryStatus, SenderRole
from app.services.container import Services
from app.services.errors import (
    ConversationUnavailable,
    InboxUnavailable,
    InvalidPayload,
    MessageTooLong,
    UserBanned,
)


async def test_send_creates_conversation_and_message(services: Services, alice, bob) -> None:
    outgoing = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="  hello  ")

    assert outgoing.message.content == "hello"  # trimmed
    assert outgoing.message.sender_role == SenderRole.INITIATOR
    assert outgoing.message.recipient_user_id == alice.id
    assert outgoing.recipient_telegram_id == alice.telegram_user_id
    assert outgoing.conversation.status == ConversationStatus.OPEN
    assert outgoing.message.delivery_status == DeliveryStatus.PENDING


async def test_second_message_reuses_open_conversation(services: Services, alice, bob) -> None:
    first = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="one")
    second = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="two")
    assert first.conversation.id == second.conversation.id


async def test_reply_round_trip_keeps_thread(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")

    reply = await services.messages.reply(
        sender=alice, source_public_id=incoming.message.public_id, text="thanks!"
    )
    assert reply.conversation.id == incoming.conversation.id
    assert reply.message.sender_role == SenderRole.RECIPIENT
    assert reply.recipient_telegram_id == bob.telegram_user_id

    # the anonymous visitor can answer the reply, still inside the same thread
    counter = await services.messages.reply(
        sender=bob, source_public_id=reply.message.public_id, text="you are welcome"
    )
    assert counter.conversation.id == incoming.conversation.id
    assert counter.message.sender_role == SenderRole.INITIATOR
    assert counter.recipient_telegram_id == alice.telegram_user_id


async def test_multiple_senders_get_separate_conversations(services: Services, alice, bob, carol) -> None:
    first = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="from bob")
    second = await services.messages.send_to_inbox(sender=carol, recipient=alice, text="from carol")
    assert first.conversation.id != second.conversation.id

    inbox = await services.messages.list_inbox(user=alice)
    assert {m.public_id for m in inbox} == {first.message.public_id, second.message.public_id}


@pytest.mark.parametrize("payload", ["", "   ", None, 42, b"bytes"])
async def test_invalid_content_rejected(services: Services, alice, bob, payload) -> None:
    with pytest.raises(InvalidPayload):
        await services.messages.send_to_inbox(sender=bob, recipient=alice, text=payload)


async def test_too_long_message_rejected(services: Services, alice, bob) -> None:
    with pytest.raises(MessageTooLong):
        await services.messages.send_to_inbox(
            sender=bob, recipient=alice, text="x" * (services.settings.max_message_length + 1)
        )


async def test_closed_inbox_rejects_messages(services: Services, alice, bob) -> None:
    await services.users.set_inbox_open(alice, is_open=False)
    with pytest.raises(InboxUnavailable):
        await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hello")


async def test_banned_sender_cannot_send(services: Services, alice, bob) -> None:
    bob.is_banned = True
    with pytest.raises(UserBanned):
        await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hello")


async def test_reply_into_blocked_conversation_is_refused(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")
    await services.moderation.block_from_message(
        user=alice, message_public_id=incoming.message.public_id
    )
    with pytest.raises(ConversationUnavailable):
        await services.messages.reply(
            sender=alice, source_public_id=incoming.message.public_id, text="nope"
        )


async def test_delete_removes_message_from_inbox(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")
    await services.messages.delete_for_recipient(user=alice, public_id=incoming.message.public_id)
    assert await services.messages.list_inbox(user=alice) == []
