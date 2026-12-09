"""Privacy invariants: what may appear in callbacks, rendered text and logs."""

from __future__ import annotations

import logging
from unittest.mock import AsyncMock, MagicMock

from aiogram.types import Message, Update

from app.bot import texts
from app.bot.keyboards import inline
from app.bot.middlewares import LoggingMiddleware
from app.core.logging import JsonFormatter, redact
from app.services.container import Services


async def test_callback_payloads_contain_only_opaque_refs(services: Services, alice, bob) -> None:
    incoming = await services.messages.send_to_inbox(sender=bob, recipient=alice, text="hi")
    keyboard = inline.message_actions(incoming.message.public_id, owner_view=True)
    payloads = [button.callback_data for row in keyboard.inline_keyboard for button in row]

    for payload in payloads:
        assert incoming.message.public_id in payload
        assert str(bob.telegram_user_id) not in payload
        assert str(alice.telegram_user_id) not in payload
        assert f":{incoming.message.id}" not in payload  # no internal database id
        assert f":{incoming.conversation.id}" not in payload


async def test_inbox_listing_hides_sender_identity(services: Services, alice, bob) -> None:
    await services.messages.send_to_inbox(sender=bob, recipient=alice, text="anonymous hello")
    items = await services.messages.list_inbox(user=alice)
    rendered = "\n".join(texts.preview(item.content) for item in items)
    assert "anonymous hello" in rendered
    assert "bob" not in rendered
    assert str(bob.telegram_user_id) not in rendered


def test_html_is_escaped_in_rendered_content() -> None:
    body = texts.NEW_MESSAGE.format(content=texts.esc("<b>xss</b> & co"))
    assert "&lt;b&gt;xss&lt;/b&gt;" in body
    assert "<b>xss</b>" not in body


def test_secrets_are_redacted_from_logs() -> None:
    line = redact("token 123456789:AAFakeTokenValue_ThatIsLongEnough12345 dsn postgresql://u:p@h/db")
    assert "AAFakeTokenValue" not in line
    assert "u:p@h" not in line


def test_log_records_are_json_without_content() -> None:
    record = logging.LogRecord(
        name="bot.update", level=logging.INFO, pathname=__file__, lineno=1,
        msg="update handled", args=(), exc_info=None,
    )
    record.update_id = 12
    record.update_type = "message"
    output = JsonFormatter().format(record)
    assert '"update_id": 12' in output
    assert "update handled" in output


async def test_logging_middleware_never_logs_message_text(caplog) -> None:
    middleware = LoggingMiddleware()
    inner = MagicMock(spec=Message)
    inner.text = "my very private secret message"
    inner.content_type = "text"
    update = MagicMock(spec=Update)
    update.event = inner
    update.update_id = 7
    update.event_type = "message"

    handler = AsyncMock(return_value=None)
    with caplog.at_level(logging.INFO, logger="bot.update"):
        await middleware(handler, update, {})

    combined = " ".join(record.getMessage() for record in caplog.records)
    assert "private secret" not in combined
    assert any(getattr(record, "update_id", None) == 7 for record in caplog.records)
