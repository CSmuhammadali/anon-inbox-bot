from __future__ import annotations

from aiogram import F, Router
from aiogram.filters import Command
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot import texts
from app.bot.handlers.common import edit_or_send
from app.bot.keyboards import inline
from app.bot.keyboards.callbacks import NavCB, SettingsCB
from app.db.models import User
from app.services.container import Services

router = Router(name="menu")


def _inbox_body(messages: list) -> str:
    lines = [texts.INBOX_HEADER, ""]
    for index, message in enumerate(messages, start=1):
        header = f"<b>#{index}</b> · {texts.fmt_time(message.created_at)}"
        lines.append(f"{header}\n{texts.preview(message.content)}")
    return "\n\n".join(lines)


# --- commands -----------------------------------------------------------


@router.message(Command("link"))
async def cmd_link(message: Message, user: User, services: Services) -> None:
    link = services.users.personal_link(user)
    await message.answer(texts.LINK_CARD.format(link=link), reply_markup=inline.share_link(link))


@router.message(Command("help"))
async def cmd_help(message: Message) -> None:
    await message.answer(texts.HELP, reply_markup=inline.back_to_menu())


@router.message(Command("messages"))
async def cmd_messages(message: Message, user: User, services: Services) -> None:
    items = await services.messages.list_inbox(user=user)
    if not items:
        await message.answer(texts.INBOX_EMPTY, reply_markup=inline.back_to_menu())
        return
    await message.answer(_inbox_body(items), reply_markup=inline.inbox_list(items))


@router.message(Command("settings"))
async def cmd_settings(message: Message, user: User) -> None:
    await message.answer(_settings_body(user), reply_markup=inline.settings_menu(user))


@router.message(Command("cancel"))
async def cmd_cancel(message: Message, state: FSMContext) -> None:
    if await state.get_state() is None:
        await message.answer(texts.NOTHING_TO_CANCEL, reply_markup=inline.main_menu())
        return
    await state.clear()
    await message.answer(texts.CANCELLED, reply_markup=inline.main_menu())


# --- navigation callbacks ----------------------------------------------


def _settings_body(user: User) -> str:
    return texts.SETTINGS.format(
        inbox="open 🔓" if user.inbox_open else "closed 🔒",
        notifications="on 🔔" if user.notifications_enabled else "off 🔕",
    )


@router.callback_query(NavCB.filter(F.action == "home"))
async def nav_home(callback: CallbackQuery, state: FSMContext, user: User, services: Services) -> None:
    await state.clear()
    await edit_or_send(
        callback, texts.WELCOME.format(link=services.users.personal_link(user)), inline.main_menu()
    )
    await callback.answer()


@router.callback_query(NavCB.filter(F.action == "cancel"))
async def nav_cancel(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await edit_or_send(callback, texts.CANCELLED, inline.main_menu())
    await callback.answer()


@router.callback_query(NavCB.filter(F.action == "link"))
async def nav_link(callback: CallbackQuery, user: User, services: Services) -> None:
    link = services.users.personal_link(user)
    await edit_or_send(callback, texts.LINK_CARD.format(link=link), inline.share_link(link))
    await callback.answer()


@router.callback_query(NavCB.filter(F.action == "help"))
async def nav_help(callback: CallbackQuery) -> None:
    await edit_or_send(callback, texts.HELP, inline.back_to_menu())
    await callback.answer()


@router.callback_query(NavCB.filter(F.action == "messages"))
async def nav_messages(callback: CallbackQuery, user: User, services: Services) -> None:
    items = await services.messages.list_inbox(user=user)
    if not items:
        await edit_or_send(callback, texts.INBOX_EMPTY, inline.back_to_menu())
    else:
        await edit_or_send(callback, _inbox_body(items), inline.inbox_list(items))
    await callback.answer()


@router.callback_query(NavCB.filter(F.action == "settings"))
async def nav_settings(callback: CallbackQuery, user: User) -> None:
    await edit_or_send(callback, _settings_body(user), inline.settings_menu(user))
    await callback.answer()


# --- settings callbacks -------------------------------------------------


@router.callback_query(SettingsCB.filter(F.action == "toggle_inbox"))
async def toggle_inbox(callback: CallbackQuery, user: User, services: Services) -> None:
    await services.users.set_inbox_open(user, is_open=not user.inbox_open)
    await services.commit()
    await edit_or_send(callback, _settings_body(user), inline.settings_menu(user))
    await callback.answer()


@router.callback_query(SettingsCB.filter(F.action == "toggle_notify"))
async def toggle_notify(callback: CallbackQuery, user: User, services: Services) -> None:
    await services.users.set_notifications(user, enabled=not user.notifications_enabled)
    await services.commit()
    await edit_or_send(callback, _settings_body(user), inline.settings_menu(user))
    await callback.answer()


@router.callback_query(SettingsCB.filter(F.action == "rotate"))
async def rotate_prompt(callback: CallbackQuery) -> None:
    await edit_or_send(
        callback,
        "🔄 Reset your anonymous link?\n\nThe current link will stop working for everyone.",
        inline.confirm_rotate(),
    )
    await callback.answer()


@router.callback_query(SettingsCB.filter(F.action == "rotate_confirm"))
async def rotate_confirm(callback: CallbackQuery, user: User, services: Services) -> None:
    await services.users.rotate_token(user)
    await services.commit()
    link = services.users.personal_link(user)
    await edit_or_send(callback, texts.SETTINGS_ROTATED.format(link=link), inline.share_link(link))
    await callback.answer()
