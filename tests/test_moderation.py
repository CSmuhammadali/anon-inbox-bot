"""Reporting, blocking and the admin moderation actions."""

from __future__ import annotations

import pytest

from app.db.models import ConversationStatus, ModerationStatus, ReportStatus
from app.services.container import Services
from app.services.errors import DuplicateReport, InboxUnavailable, NotAuthorized


async def test_report_marks_message_and_records_offender(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="rude words")
    report = await services.moderation.report_message(
        user=alice, message_public_id=incoming.message.public_id, reason="harassment"
    )
    assert report.status == ReportStatus.PENDING
    assert report.reported_user_id == bob.id
    assert report.reporter_user_id == alice.id
    assert incoming.message.moderation_status == ModerationStatus.REPORTED


async def test_duplicate_report_is_rejected(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="rude")
    await services.moderation.report_message(
        user=alice, message_public_id=incoming.message.public_id, reason="spam"
    )
    with pytest.raises(DuplicateReport):
        await services.moderation.report_message(
            user=alice, message_public_id=incoming.message.public_id, reason="spam again"
        )


async def test_report_reason_is_truncated(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="rude")
    report = await services.moderation.report_message(
        user=alice, message_public_id=incoming.message.public_id, reason="x" * 5000
    )
    assert len(report.reason or "") == services.settings.max_report_reason_length


async def test_block_closes_thread_and_prevents_new_conversations(
    services: Services, alice, bob
) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="spam")
    await services.moderation.block_from_message(
        user=alice, message_public_id=incoming.message.public_id
    )
    assert incoming.conversation.status == ConversationStatus.BLOCKED

    with pytest.raises(InboxUnavailable):
        await services.messages.send_to_inbox(sender=bob, recipient=alice, text="again")


async def test_pending_report_card_hides_telegram_identity(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="abusive")
    await services.moderation.report_message(
        user=alice, message_public_id=incoming.message.public_id, reason="abuse"
    )
    cards = await services.moderation.pending_reports(limit=5)
    assert len(cards) == 1
    card = cards[0]
    rendered = f"{card.public_id}{card.conversation_ref}{card.offender_ref}{card.reason}"
    assert str(bob.telegram_user_id) not in rendered
    assert "bob" not in rendered
    assert card.content == "abusive"  # moderators do need the content


async def test_admin_ban_action_bans_offender_and_removes_message(
    services: Services, alice, bob
) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="abusive")
    report = await services.moderation.report_message(
        user=alice, message_public_id=incoming.message.public_id, reason="abuse"
    )
    moderator = await services.users.get_or_register(telegram_user_id=777, username="admin")

    resolved = await services.moderation.resolve_report(
        moderator=moderator, report_public_id=report.public_id, action="ban"
    )
    assert resolved.status == ReportStatus.ACTIONED
    assert bob.is_banned is True
    assert incoming.message.moderation_status == ModerationStatus.REMOVED

    unbanned = await services.moderation.unban(moderator=moderator, user_ref=bob.public_token)
    assert unbanned is not None and unbanned.is_banned is False


async def test_dismiss_leaves_offender_alone(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="fine")
    report = await services.moderation.report_message(
        user=alice, message_public_id=incoming.message.public_id, reason="mistake"
    )
    moderator = await services.users.get_or_register(telegram_user_id=777, username="admin")
    resolved = await services.moderation.resolve_report(
        moderator=moderator, report_public_id=report.public_id, action="dismiss"
    )
    assert resolved.status == ReportStatus.DISMISSED
    assert bob.is_banned is False


@pytest.mark.parametrize("ref", ["", "bogus", None, 1])
async def test_forged_report_reference_rejected(services: Services, alice, ref) -> None:
    with pytest.raises(NotAuthorized):
        await services.moderation.resolve_report(moderator=alice, report_public_id=ref, action="ban")


async def test_stats_are_collected(services: Services, alice, bob) -> None:
    await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")
    stats = await services.stats.collect()
    assert stats.users_total >= 2
    assert stats.messages_total == 1
    assert stats.conversations_open == 1
    assert stats.reports_pending == 0


async def test_admin_can_ban_and_unban_by_public_token(services: Services, alice, bob) -> None:
    moderator = await services.users.get_or_register(telegram_user_id=777, username="admin")

    banned = await services.moderation.ban(
        moderator=moderator, user_ref=bob.public_token, reason="spam"
    )
    assert banned is not None and banned.is_banned is True
    assert [u.id for u in await services.moderation.list_banned()] == [bob.id]

    await services.moderation.unban(moderator=moderator, user_ref=bob.public_token)
    assert bob.is_banned is False
    assert await services.moderation.list_banned() == []


async def test_ban_of_unknown_token_is_a_noop(services: Services, alice) -> None:
    assert await services.moderation.ban(moderator=alice, user_ref="Zz09-_Zz09-_Zz09") is None


async def test_admin_view_user_messages_shows_both_directions_unmasked(
    services: Services, alice, bob
) -> None:
    """/dms is the deliberate exception to the anonymity guarantee: admin-only,
    by design, and it must show real content and the counterpart's public
    token so an operator can audit a user's full transcript on request."""
    moderator = await services.users.get_or_register(telegram_user_id=777, username="admin")

    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hey alice")
    await services.messages.reply(
        sender=alice, source_public_id=incoming.message.public_id, text="hey bob"
    )

    result = await services.moderation.view_user_messages(moderator=moderator, user_ref=bob.public_token)
    assert result is not None
    target, cards = result
    assert target.id == bob.id
    assert len(cards) == 2

    sent_card = next(c for c in cards if c.direction == "sent")
    received_card = next(c for c in cards if c.direction == "received")
    assert sent_card.content == "hey alice"
    assert sent_card.counterpart_token == alice.public_token
    assert received_card.content == "hey bob"
    assert received_card.counterpart_token == alice.public_token


async def test_admin_view_user_messages_unknown_token_returns_none(
    services: Services, alice
) -> None:
    result = await services.moderation.view_user_messages(
        moderator=alice, user_ref="Zz09-_Zz09-_Zz09"
    )
    assert result is None
