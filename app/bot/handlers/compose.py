from __future__ import annotations

from aiogram import F, Router
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message

from app.bot import texts
from app.bot.delivery import DeliveryOutcome, DeliveryService
from app.bot.handlers.common import domain_error_text, edit_or_send
from app.bot.handlers.start import enter_compose_mode
from app.bot.keyboards import inline
from app.bot.keyboards.callbacks import ComposeCB
from app.bot.states import ComposeStates
from app.db.models import User
from app.services.container import Services
from app.services.errors import DomainError, InboxNotFound, SelfMessageError
from app.services.messages import OutgoingMessage

router = Router(name="compose")


async def deliver_and_finalize(
    *, services: Services, delivery: DeliveryService, outgoing: OutgoingMessage
) -> bool:
    """Persist first, then deliver, then record the delivery result."""
    await services.commit()
    outcome, telegram_message_id = await delivery.deliver(outgoing)
    if outcome is DeliveryOutcome.DELIVERED:
        await services.messages.mark_delivered(outgoing.message, telegram_message_id)
    else:
        await services.messages.mark_undeliverable(
            outgoing.message, unreachable=outcome is DeliveryOutcome.UNREACHABLE
        )
    await services.commit()
    return outcome is DeliveryOutcome.DELIVERED


@router.message(ComposeStates.waiting_for_anonymous_message, F.text)
async def send_anonymous_message(
    message: Message,
    state: FSMContext,
    user: User,
    services: Services,
    delivery: DeliveryService,
) -> None:
    data = await state.get_data()
    token = data.get("recipient_token")
    try:
        recipient = await services.users.resolve_inbox(token, viewer=user)
        outgoing = await services.messages.send_to_inbox(
            sender=user, recipient=recipient, text=message.text
        )
    except DomainError as error:
        await message.answer(domain_error_text(error, services.settings))
        if isinstance(error, (InboxNotFound, SelfMessageError)):
            await state.clear()
        return

    delivered = await deliver_and_finalize(services=services, delivery=delivery, outgoing=outgoing)
    await state.clear()
    await message.answer(
        texts.COMPOSE_SENT if delivered else texts.COMPOSE_UNDELIVERABLE,
        reply_markup=inline.after_sent(recipient.public_token),
    )


@router.message(ComposeStates.waiting_for_anonymous_message)
async def reject_non_text(message: Message) -> None:
    await message.answer(texts.COMPOSE_NOT_TEXT, reply_markup=inline.cancel_only())


@router.callback_query(ComposeCB.filter())
async def compose_again(
    callback: CallbackQuery,
    callback_data: ComposeCB,
    state: FSMContext,
    user: User,
    services: Services,
) -> None:
    try:
        owner = await services.users.resolve_inbox(callback_data.token, viewer=user)
    except DomainError as error:
        await edit_or_send(callback, domain_error_text(error, services.settings), inline.main_menu())
        await callback.answer()
        return
    if isinstance(callback.message, Message):
        await enter_compose_mode(
            message=callback.message,
            state=state,
            owner_username=owner.username,
            token=owner.public_token,
            limit=services.settings.max_message_length,
        )
    await callback.answer()
