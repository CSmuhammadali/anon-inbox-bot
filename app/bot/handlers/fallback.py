from __future__ import annotations

from aiogram import Router
from aiogram.types import CallbackQuery, Message

from app.bot import texts
from app.bot.keyboards import inline

router = Router(name="fallback")


@router.callback_query()
async def stale_callback(callback: CallbackQuery) -> None:
    """Unknown or expired callback data — never trusted, never acted upon."""
    await callback.answer(texts.EXPIRED_ACTION.replace("⌛ ", ""), show_alert=True)


@router.message()
async def unexpected_message(message: Message) -> None:
    await message.answer(texts.UNEXPECTED_INPUT, reply_markup=inline.main_menu())
