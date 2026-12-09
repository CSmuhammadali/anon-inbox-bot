"""Handler-level tests with the Telegram API mocked.

These cover the flows a user actually walks through: opening a deep link,
sending an anonymous message, and replying to it.
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest
import pytest_asyncio
from aiogram import Bot
from aiogram.filters import CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.fsm.storage.base import StorageKey
from aiogram.fsm.storage.memory import MemoryStorage
from aiogram.types import CallbackQuery, Message

from app.bot import texts
from app.bot.delivery import DeliveryOutcome, DeliveryService
from app.bot.handlers import compose, conversation, fallback, start
from app.bot.keyboards.callbacks import MsgCB
from app.bot.states import ComposeStates, ReplyStates
from app.db.models import DeliveryStatus
from app.services.container import Services


def fake_message(text: str | None = None, bot: Bot | None = None) -> MagicMock:
    message = MagicMock(spec=Message)
    message.text = text
    message.bot = bot
    message.answer = AsyncMock()
    # aiogram returns awaitable API objects from these methods; AsyncMock is close enough
    message.edit_text = AsyncMock()
    return message


def fake_callback(bot: Bot | None = None) -> MagicMock:
    callback = MagicMock(spec=CallbackQuery)
    callback.message = fake_message(bot=bot)
    callback.bot = bot
    callback.from_user = MagicMock(id=999)
    callback.answer = AsyncMock()
    return callback


def answered_texts(message: MagicMock) -> list[str]:
    return [call.args[0] if call.args else call.kwargs["text"] for call in message.answer.await_args_list]


@pytest.fixture
def telegram_bot() -> MagicMock:
    bot = MagicMock(spec=Bot)
    bot.send_message = AsyncMock(return_value=MagicMock(message_id=555))
    return bot


@pytest.fixture
def delivery(telegram_bot: MagicMock) -> DeliveryService:
    return DeliveryService(telegram_bot)


@pytest_asyncio.fixture
async def state() -> FSMContext:
    return FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=1, user_id=1))


async def test_deeplink_enters_compose_mode(services: Services, alice, bob, state: FSMContext) -> None:
    message = fake_message()
    await start.start_with_token(
        message=message,
        command=CommandObject(command="start", args=alice.public_token),
        state=state,
        user=bob,
        services=services,
    )

    assert await state.get_state() == ComposeStates.waiting_for_anonymous_message
    assert (await state.get_data())["recipient_token"] == alice.public_token
    prompt = answered_texts(message)[0]
    assert "@alice" in prompt
    assert str(alice.telegram_user_id) not in prompt


async def test_deeplink_with_invalid_token(services: Services, bob, state: FSMContext) -> None:
    message = fake_message()
    await start.start_with_token(
        message=message,
        command=CommandObject(command="start", args="not-a-real-token"),
        state=state,
        user=bob,
        services=services,
    )
    assert answered_texts(message) == [texts.INVALID_LINK]
    assert await state.get_state() is None


async def test_deeplink_to_closed_inbox_looks_invalid(
    services: Services, alice, bob, state: FSMContext
) -> None:
    """A closed inbox must not be distinguishable from a non-existent one."""
    await services.users.set_inbox_open(alice, is_open=False)
    message = fake_message()
    await start.start_with_token(
        message=message,
        command=CommandObject(command="start", args=alice.public_token),
        state=state,
        user=bob,
        services=services,
    )
    assert answered_texts(message) == [texts.INVALID_LINK]


async def test_own_link_is_refused(services: Services, alice, state: FSMContext) -> None:
    message = fake_message()
    await start.start_with_token(
        message=message,
        command=CommandObject(command="start", args=alice.public_token),
        state=state,
        user=alice,
        services=services,
    )
    assert answered_texts(message) == [texts.SELF_LINK]
    assert await state.get_state() is None


async def test_full_send_and_reply_flow(
    services: Services, alice, bob, state: FSMContext, delivery: DeliveryService, telegram_bot: MagicMock
) -> None:
    # 1. Bob opens Alice's link and writes a message.
    await state.set_state(ComposeStates.waiting_for_anonymous_message)
    await state.update_data(recipient_token=alice.public_token)

    sender_message = fake_message("Hey! I really like your content.")
    await compose.send_anonymous_message(
        message=sender_message, state=state, user=bob, services=services, delivery=delivery
    )

    assert answered_texts(sender_message)[-1] == texts.COMPOSE_SENT
    assert await state.get_state() is None

    delivered = telegram_bot.send_message.await_args
    assert delivered.kwargs["chat_id"] == alice.telegram_user_id
    body = delivered.kwargs["text"]
    assert "I really like your content" in body
    # nothing about Bob leaks into Alice's notification
    assert str(bob.telegram_user_id) not in body
    assert "bob" not in body.lower()

    inbox = await services.messages.list_inbox(user=alice)
    assert len(inbox) == 1
    assert inbox[0].delivery_status == DeliveryStatus.DELIVERED
    assert inbox[0].telegram_message_id == 555

    # 2. Alice taps "Reply" on that message.
    callback = fake_callback(bot=telegram_bot)
    reply_state = FSMContext(storage=MemoryStorage(), key=StorageKey(bot_id=1, chat_id=2, user_id=2))
    await conversation.start_reply(
        callback=callback,
        callback_data=MsgCB(action="reply", ref=inbox[0].public_id),
        state=reply_state,
        user=alice,
        services=services,
    )
    assert await reply_state.get_state() == ReplyStates.waiting_for_reply

    # 3. Alice's reply reaches Bob, still anonymously.
    reply_message = fake_message("Thank you! <3")
    await conversation.send_reply(
        message=reply_message, state=reply_state, user=alice, services=services, delivery=delivery
    )
    assert answered_texts(reply_message)[-1] == texts.REPLY_SENT

    reply_delivery = telegram_bot.send_message.await_args
    assert reply_delivery.kwargs["chat_id"] == bob.telegram_user_id
    reply_body = reply_delivery.kwargs["text"]
    assert "Thank you!" in reply_body
    assert "&lt;3" in reply_body  # user content is HTML-escaped
    assert str(alice.telegram_user_id) not in reply_body
    assert "alice" not in reply_body.lower()


async def test_unreachable_recipient_is_recorded(
    services: Services, alice, bob, state: FSMContext, telegram_bot: MagicMock
) -> None:
    from aiogram.exceptions import TelegramForbiddenError

    telegram_bot.send_message = AsyncMock(
        side_effect=TelegramForbiddenError(method=MagicMock(), message="bot was blocked by the user")
    )
    delivery = DeliveryService(telegram_bot)

    await state.set_state(ComposeStates.waiting_for_anonymous_message)
    await state.update_data(recipient_token=alice.public_token)
    sender_message = fake_message("hello?")
    await compose.send_anonymous_message(
        message=sender_message, state=state, user=bob, services=services, delivery=delivery
    )

    assert answered_texts(sender_message)[-1] == texts.COMPOSE_UNDELIVERABLE
    inbox = await services.messages.list_inbox(user=alice)
    assert inbox[0].delivery_status == DeliveryStatus.UNREACHABLE


async def test_non_text_message_is_rejected_politely(state: FSMContext) -> None:
    message = fake_message(None)
    await compose.reject_non_text(message=message)
    assert answered_texts(message) == [texts.COMPOSE_NOT_TEXT]


async def test_rate_limited_sender_gets_friendly_notice(
    services: Services, alice, bob, state: FSMContext, delivery: DeliveryService
) -> None:
    await state.set_state(ComposeStates.waiting_for_anonymous_message)
    await state.update_data(recipient_token=alice.public_token)
    for index in range(services.settings.rate_limit_per_minute + 1):
        message = fake_message(f"message {index}")
        await state.set_state(ComposeStates.waiting_for_anonymous_message)
        await state.update_data(recipient_token=alice.public_token)
        await compose.send_anonymous_message(
            message=message, state=state, user=bob, services=services, delivery=delivery
        )
    assert "too fast" in answered_texts(message)[-1]


async def test_unauthorized_callback_is_refused(services: Services, alice, bob, carol) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="secret")
    callback = fake_callback()
    await conversation.open_message(
        callback=callback,
        callback_data=MsgCB(action="open", ref=incoming.message.public_id),
        user=carol,
        services=services,
    )
    callback.answer.assert_awaited()
    assert callback.answer.await_args.args[0] == texts.EXPIRED_ACTION
    # the content never reaches the third party
    callback.message.edit_text.assert_not_awaited()


async def test_stale_callback_answered(services: Services) -> None:
    callback = fake_callback()
    await fallback.stale_callback(callback=callback)
    callback.answer.assert_awaited()


async def test_block_via_callback(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="spam")
    callback = fake_callback()
    await conversation.block_sender(
        callback=callback,
        callback_data=MsgCB(action="block", ref=incoming.message.public_id),
        user=alice,
        services=services,
    )
    assert callback.message.edit_text.await_args.args[0] == texts.BLOCK_DONE


async def test_delivery_outcome_enum_used_for_failures(telegram_bot: MagicMock, services, alice, bob) -> None:
    telegram_bot.send_message = AsyncMock(side_effect=RuntimeError("boom"))
    delivery = DeliveryService(telegram_bot)
    outgoing = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")
    outcome, message_id = await delivery.deliver(outgoing)
    assert outcome is DeliveryOutcome.FAILED
    assert message_id is None
