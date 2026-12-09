"""Receiving side: opening, replying to, reporting and blocking messages.

Every handler here starts from an opaque public id that is re-authorized
against the acting user before anything happens.
"""

from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot import texts
from app.bot.delivery import DeliveryService
from app.bot.handlers.common import domain_error_text, edit_or_send
from app.bot.handlers.compose import deliver_and_finalize
from app.bot.keyboards import inline
from app.bot.keyboards.callbacks import MsgCB
from app.bot.notifications import notify_admins
from app.bot.states import ReplyStates, ReportStates
from app.db.models import SenderRole, User
from app.services.container import Services
from app.services.errors import DomainError

router = Router(name="conversation")


def _render_message(message) -> str:
    template = texts.NEW_REPLY if message.sender_role == SenderRole.RECIPIENT else texts.NEW_MESSAGE
    return template.format(content=texts.esc(message.content or ""))


@router.callback_query(MsgCB.filter(F.action == "open"))
async def open_message(
    callback: CallbackQuery, callback_data: MsgCB, user: User, services: Services
) -> None:
    try:
        message = await services.messages.get_authorized_message(user=user, public_id=callback_data.ref)
    except DomainError as error:
        await callback.answer(domain_error_text(error, services.settings), show_alert=True)
        return
    owner_view = message.sender_role == SenderRole.INITIATOR
    await edit_or_send(
        callback, _render_message(message), inline.message_actions(message.public_id, owner_view=owner_view)
    )
    await callback.answer()


@router.callback_query(MsgCB.filter(F.action == "reply"))
async def start_reply(
    callback: CallbackQuery,
    callback_data: MsgCB,
    state: FSMContext,
    user: User,
    services: Services,
) -> None:
    try:
        message = await services.messages.get_authorized_message(user=user, public_id=callback_data.ref)
    except DomainError as error:
        await callback.answer(domain_error_text(error, services.settings), show_alert=True)
        return
    await state.set_state(ReplyStates.waiting_for_reply)
    await state.update_data(source_message=message.public_id)
    if isinstance(callback.message, Message):
        await callback.message.answer(texts.REPLY_PROMPT, reply_markup=inline.cancel_only())
    await callback.answer()


@router.message(ReplyStates.waiting_for_reply, F.text)
async def send_reply(
    message: Message,
    state: FSMContext,
    user: User,
    services: Services,
    delivery: DeliveryService,
) -> None:
    data = await state.get_data()
    source = data.get("source_message", "")
    try:
        outgoing = await services.messages.reply(
            sender=user, source_public_id=source, text=message.text
        )
    except DomainError as error:
        await message.answer(domain_error_text(error, services.settings))
        return

    delivered = await deliver_and_finalize(services=services, delivery=delivery, outgoing=outgoing)
    await state.clear()
    await message.answer(
        texts.REPLY_SENT if delivered else texts.COMPOSE_UNDELIVERABLE,
        reply_markup=inline.main_menu(),
    )


@router.message(ReplyStates.waiting_for_reply)
async def reject_non_text_reply(message: Message) -> None:
    await message.answer(texts.COMPOSE_NOT_TEXT, reply_markup=inline.cancel_only())


@router.callback_query(MsgCB.filter(F.action == "report"))
async def start_report(
    callback: CallbackQuery,
    callback_data: MsgCB,
    state: FSMContext,
    user: User,
    services: Services,
) -> None:
    try:
        message = await services.messages.get_authorized_message(user=user, public_id=callback_data.ref)
    except DomainError as error:
        await callback.answer(domain_error_text(error, services.settings), show_alert=True)
        return
    await state.set_state(ReportStates.waiting_for_reason)
    await state.update_data(reported_message=message.public_id)
    if isinstance(callback.message, Message):
        await callback.message.answer(texts.REPORT_PROMPT, reply_markup=inline.cancel_only())
    await callback.answer()


@router.message(ReportStates.waiting_for_reason, F.text)
async def submit_report(message: Message, state: FSMContext, user: User, services: Services) -> None:
    data = await state.get_data()
    try:
        await services.moderation.report_message(
            user=user, message_public_id=data.get("reported_message", ""), reason=message.text
        )
    except DomainError as error:
        await state.clear()
        await message.answer(domain_error_text(error, services.settings), reply_markup=inline.main_menu())
        return
    await services.commit()
    await state.clear()
    await message.answer(texts.REPORT_DONE, reply_markup=inline.main_menu())
    if message.bot is not None:
        await notify_admins(
            message.bot, services.settings.admin_ids, "🚩 A new report is waiting in /admin."
        )


@router.callback_query(MsgCB.filter(F.action == "block"))
async def block_sender(
    callback: CallbackQuery, callback_data: MsgCB, user: User, services: Services
) -> None:
    try:
        await services.moderation.block_from_message(user=user, message_public_id=callback_data.ref)
    except DomainError as error:
        await callback.answer(domain_error_text(error, services.settings), show_alert=True)
        return
    await services.commit()
    await edit_or_send(callback, texts.BLOCK_DONE, inline.back_to_menu())
    await callback.answer()


@router.callback_query(MsgCB.filter(F.action == "delete"))
async def delete_message(
    callback: CallbackQuery, callback_data: MsgCB, user: User, services: Services
) -> None:
    try:
        await services.messages.delete_for_recipient(user=user, public_id=callback_data.ref)
    except DomainError as error:
        await callback.answer(domain_error_text(error, services.settings), show_alert=True)
        return
    await services.commit()
    await edit_or_send(callback, texts.DELETE_DONE, inline.back_to_menu())
    await callback.answer()
