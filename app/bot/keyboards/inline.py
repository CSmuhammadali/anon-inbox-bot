from __future__ import annotations

from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from app.bot.keyboards.callbacks import AdminCB, ComposeCB, MsgCB, NavCB, SettingsCB
from app.db.models import Message, User


def main_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✉️ My Anonymous Link", callback_data=NavCB(action="link"))
    builder.button(text="📨 My Messages", callback_data=NavCB(action="messages"))
    builder.button(text="⚙️ Settings", callback_data=NavCB(action="settings"))
    builder.button(text="ℹ️ Help", callback_data=NavCB(action="help"))
    builder.adjust(1, 1, 2)
    return builder.as_markup()


def back_to_menu() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Back", callback_data=NavCB(action="home").pack())]
        ]
    )


def share_link(link: str) -> InlineKeyboardMarkup:
    share_url = f"https://t.me/share/url?url={link}&text=Send%20me%20an%20anonymous%20message"
    builder = InlineKeyboardBuilder()
    builder.button(text="📤 Share link", url=share_url)
    builder.button(text="⬅️ Back", callback_data=NavCB(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def cancel_only() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="✖️ Cancel", callback_data=NavCB(action="cancel").pack())]
        ]
    )


def message_actions(public_id: str, *, owner_view: bool) -> InlineKeyboardMarkup:
    """Actions attached to a received message.

    ``owner_view`` is True for the inbox owner (who may also block/delete) and
    False for the anonymous visitor reading a reply.
    """
    builder = InlineKeyboardBuilder()
    builder.button(text="💬 Reply", callback_data=MsgCB(action="reply", ref=public_id))
    builder.button(text="🚫 Report", callback_data=MsgCB(action="report", ref=public_id))
    if owner_view:
        builder.button(text="🚷 Block", callback_data=MsgCB(action="block", ref=public_id))
        builder.button(text="🗑 Delete", callback_data=MsgCB(action="delete", ref=public_id))
        builder.adjust(2, 2)
    else:
        builder.adjust(2)
    return builder.as_markup()


def inbox_list(messages: list[Message]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for index, message in enumerate(messages, start=1):
        builder.button(text=f"#{index}", callback_data=MsgCB(action="open", ref=message.public_id))
    builder.adjust(5)
    builder.row(InlineKeyboardButton(text="⬅️ Back", callback_data=NavCB(action="home").pack()))
    return builder.as_markup()


def settings_menu(user: User) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(
        text=("🔓 Inbox: open" if user.inbox_open else "🔒 Inbox: closed"),
        callback_data=SettingsCB(action="toggle_inbox"),
    )
    builder.button(
        text=("🔔 Notifications: on" if user.notifications_enabled else "🔕 Notifications: off"),
        callback_data=SettingsCB(action="toggle_notify"),
    )
    builder.button(text="🔄 Reset my link", callback_data=SettingsCB(action="rotate"))
    builder.button(text="⬅️ Back", callback_data=NavCB(action="home"))
    builder.adjust(1)
    return builder.as_markup()


def confirm_rotate() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✅ Yes, reset it", callback_data=SettingsCB(action="rotate_confirm"))
    builder.button(text="✖️ Keep current link", callback_data=NavCB(action="settings"))
    builder.adjust(1)
    return builder.as_markup()


def admin_menu() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📊 Statistics", callback_data=AdminCB(action="stats"))
    builder.button(text="🚩 Reports", callback_data=AdminCB(action="reports"))
    builder.button(text="📣 Broadcast", callback_data=AdminCB(action="broadcast"))
    builder.button(text="🩺 Health", callback_data=AdminCB(action="health"))
    builder.button(text="⛔ Banned users", callback_data=AdminCB(action="banned"))
    builder.adjust(2, 2, 1)
    return builder.as_markup()


def admin_banned_list(users: list[User]) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    for user in users:
        builder.button(
            text=f"♻️ Unban {user.public_token[:6]}…",
            callback_data=AdminCB(action="unban", ref=user.public_token),
        )
    builder.button(text="⬅️ Admin menu", callback_data=AdminCB(action="menu"))
    builder.adjust(1)
    return builder.as_markup()


def admin_back() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        inline_keyboard=[
            [InlineKeyboardButton(text="⬅️ Admin menu", callback_data=AdminCB(action="menu").pack())]
        ]
    )


def admin_report_actions(report_public_id: str, *, offset: int) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="⛔ Ban sender", callback_data=AdminCB(action="ban", ref=report_public_id))
    builder.button(text="✅ Dismiss", callback_data=AdminCB(action="dismiss", ref=report_public_id))
    builder.button(text="➡️ Next", callback_data=AdminCB(action="reports", offset=offset + 1))
    builder.button(text="⬅️ Admin menu", callback_data=AdminCB(action="menu"))
    builder.adjust(2, 2)
    return builder.as_markup()


def admin_broadcast_confirm() -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="📣 Send to everyone", callback_data=AdminCB(action="confirm"))
    builder.button(text="✖️ Abort", callback_data=AdminCB(action="menu"))
    builder.adjust(1)
    return builder.as_markup()


def after_sent(token: str) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()
    builder.button(text="✍️ Write another", callback_data=ComposeCB(token=token))
    builder.button(text="🏠 My inbox", callback_data=NavCB(action="home"))
    builder.adjust(1)
    return builder.as_markup()
