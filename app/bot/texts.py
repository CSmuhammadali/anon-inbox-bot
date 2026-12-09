"""All user-facing copy in one place (HTML parse mode).

Nothing in this module may render a Telegram id, a username of a message
author, or any internal database id.
"""

from __future__ import annotations

import html
from datetime import datetime

MAX_PREVIEW = 60


def esc(value: object) -> str:
    return html.escape(str(value), quote=False)


def fmt_time(value: datetime | None) -> str:
    if value is None:
        return "—"
    return value.strftime("%d %b %Y, %H:%M")


def preview(text: str | None, limit: int = MAX_PREVIEW) -> str:
    if not text:
        return "—"
    flat = " ".join(text.split())
    if len(flat) > limit:
        flat = flat[: limit - 1] + "…"
    return esc(flat)


def display_name(*, first_name: str | None, last_name: str | None, username: str | None) -> str:
    """Admin-only rendering of a real Telegram identity. Never call this for
    anything a non-admin user might see — it defeats the anonymity guarantee."""
    name = " ".join(part for part in (first_name, last_name) if part).strip()
    if username:
        return f"{esc(name)} (@{esc(username)})" if name else f"@{esc(username)}"
    return esc(name) if name else "—"


WELCOME = (
    "👋 <b>Welcome to your anonymous inbox!</b>\n\n"
    "Create your personal inbox and receive honest messages from your friends, "
    "followers or audience — they will never know who you are talking to, "
    "and you will never know who wrote to you.\n\n"
    "🔗 <b>Your personal link:</b>\n<code>{link}</code>\n\n"
    "Share it in your Telegram bio, stories, channel or Instagram and start "
    "receiving anonymous messages."
)

LINK_CARD = (
    "✉️ <b>Your anonymous link</b>\n\n"
    "<code>{link}</code>\n\n"
    "Tap the link to copy it. Anyone who opens it can send you an anonymous message."
)

HELP = (
    "ℹ️ <b>How it works</b>\n\n"
    "1. Share your personal link.\n"
    "2. Anyone who opens it can write you an anonymous message.\n"
    "3. You receive the message without seeing who sent it.\n"
    "4. You can reply — the reply stays anonymous in both directions.\n\n"
    "<b>Commands</b>\n"
    "/start — main menu\n"
    "/link — your anonymous link\n"
    "/messages — your inbox\n"
    "/settings — inbox settings\n"
    "/help — this page\n"
    "/cancel — cancel the current action\n\n"
    "Abuse is not tolerated: every message can be reported and blocked."
)

COMPOSE_PROMPT = (
    "💬 <b>Send an anonymous message to {target}</b>\n\n"
    "Write your message below — it can be up to {limit} characters."
)
COMPOSE_TARGET_FALLBACK = "this inbox"
COMPOSE_SENT = "✅ Your anonymous message has been sent."
COMPOSE_UNDELIVERABLE = "⚠️ Your message was saved but could not be delivered right now."
COMPOSE_NOT_TEXT = "✍️ Only text messages are supported for now. Please type your message."

INVALID_LINK = "❌ This anonymous inbox link is invalid or expired."
INBOX_UNAVAILABLE = "🚫 This inbox is not accepting messages right now."
SELF_LINK = "🙂 That is your own inbox link. Share it with others so they can write to you!"

NEW_MESSAGE = (
    "📨 <b>Anonymous message</b>\n\n"
    "You received a new anonymous message:\n\n"
    "<blockquote>{content}</blockquote>"
)
NEW_REPLY = "💬 <b>Reply from your anonymous chat</b>\n\n<blockquote>{content}</blockquote>"

REPLY_PROMPT = "✏️ Write your anonymous reply:"
REPLY_SENT = "✅ Your reply has been delivered."
REPLY_UNAVAILABLE = "🚫 This conversation is closed — you can no longer reply here."

REPORT_PROMPT = (
    "🚫 <b>Report this message</b>\n\n"
    "Describe the problem in a few words (spam, harassment, threats…). "
    "Moderators will review it."
)
REPORT_DONE = "✅ Thanks. The message has been reported to moderators."
REPORT_DUPLICATE = "ℹ️ You have already reported this message."

BLOCK_DONE = "🚷 Blocked. This sender can no longer write to you."
DELETE_DONE = "🗑 Message deleted."

INBOX_EMPTY = "📭 Your inbox is empty. Share your link to start receiving messages!"
INBOX_HEADER = "📨 <b>Your latest messages</b>\n\nTap a message to open it."

SETTINGS = (
    "⚙️ <b>Settings</b>\n\n"
    "Inbox: {inbox}\n"
    "Notifications: {notifications}\n\n"
    "Resetting your link makes the old one stop working immediately."
)
SETTINGS_ROTATED = "🔄 Your link has been reset.\n\n<code>{link}</code>"

CANCELLED = "✅ Cancelled."
NOTHING_TO_CANCEL = "There is nothing to cancel."

BANNED = "🚫 Your account has been restricted for violating the rules."
RATE_LIMITED = "🐢 You are sending messages too fast. Please try again in {retry_after} seconds."
TOO_LONG = "✂️ That message is too long. Maximum {limit} characters."
EMPTY_MESSAGE = "✍️ Please send some text."
GENERIC_ERROR = "😕 Something went wrong. Please try again a bit later."
EXPIRED_ACTION = "⌛ This action is no longer available."
UNEXPECTED_INPUT = (
    "🤖 I did not expect a message right now.\n\n"
    "Use /messages to read your inbox, /link to get your anonymous link, or /help for the full guide."
)

ADMIN_MENU = "🛠 <b>Admin panel</b>\n\nChoose a section:"
ADMIN_STATS = (
    "📊 <b>Statistics</b>\n\n"
    "Users: <b>{users_total}</b> (banned: {users_banned})\n"
    "Conversations: <b>{conversations_total}</b> (open: {conversations_open})\n"
    "Messages: <b>{messages_total}</b> (last 24h: {messages_last_24h})\n"
    "Pending reports: <b>{reports_pending}</b>"
)
ADMIN_REPORT_CARD = (
    "🚩 <b>Report {public_id}</b>\n\n"
    "Conversation: <code>{conversation_ref}</code>\n"
    "Offender: <code>{offender_ref}</code>{banned}\n"
    "Reason: {reason}\n"
    "Created: {created_at}\n\n"
    "Content:\n<blockquote>{content}</blockquote>"
)
ADMIN_NO_REPORTS = "✅ No pending reports."
ADMIN_BROADCAST_PROMPT = "📣 Send the broadcast text (HTML allowed). /cancel to abort."
ADMIN_BROADCAST_CONFIRM = "📣 Preview:\n\n{preview}\n\nSend to all users?"
ADMIN_BROADCAST_RESULT = "📣 Broadcast finished. Delivered: <b>{sent}</b>, failed: <b>{failed}</b>."

ADMIN_DMS_HEADER = "🔍 <b>Full transcript</b> — {name} · token <code>{token}</code>"
ADMIN_WHOIS = (
    "👤 <b>{name}</b>\n"
    "Telegram ID: <code>{telegram_id}</code>\n"
    "Public token: <code>{token}</code>\n"
    "Banned: {banned}\n"
    "Joined: {joined}"
)
ADMIN_HEALTH = (
    "🩺 <b>Health</b>\n\n"
    "Database: {database}\n"
    "Redis: {redis}\n"
    "Environment: <code>{environment}</code>"
)
ADMIN_ACTION_DONE = "✅ Done."
ADMIN_BANNED_LIST = "⛔ <b>Banned users</b>\n\nTap a user to unban."
ADMIN_NO_BANNED = "✅ Nobody is banned."
