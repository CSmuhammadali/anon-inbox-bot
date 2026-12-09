from __future__ import annotations

from aiogram import Router
from aiogram.filters import CommandObject, CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message

from app.bot import texts
from app.bot.handlers.common import domain_error_text
from app.bot.keyboards import inline
from app.bot.states import ComposeStates
from app.db.models import User
from app.services.container import Services
from app.services.errors import InboxNotFound, InboxUnavailable, RateLimited, SelfMessageError

router = Router(name="start")


async def enter_compose_mode(
    *, message: Message, state: FSMContext, owner_username: str | None, token: str, limit: int
) -> None:
    await state.set_state(ComposeStates.waiting_for_anonymous_message)
    await state.update_data(recipient_token=token)
    target = f"@{texts.esc(owner_username)}" if owner_username else texts.COMPOSE_TARGET_FALLBACK
    await message.answer(
        texts.COMPOSE_PROMPT.format(target=target, limit=limit),
        reply_markup=inline.cancel_only(),
    )


@router.message(CommandStart(deep_link=True))
async def start_with_token(
    message: Message,
    command: CommandObject,
    state: FSMContext,
    user: User,
    services: Services,
) -> None:
    """Resolve a deep link server-side; never trust the start parameter."""
    await state.clear()
    try:
        await services.messages.guard_link_probe(user)
        owner = await services.users.resolve_inbox(command.args, viewer=user)
    except RateLimited as error:
        await message.answer(domain_error_text(error, services.settings))
        return
    except SelfMessageError:
        await message.answer(texts.SELF_LINK, reply_markup=inline.main_menu())
        return
    except (InboxNotFound, InboxUnavailable):
        # identical copy for "unknown" and "banned owner" — no user enumeration
        await message.answer(texts.INVALID_LINK, reply_markup=inline.main_menu())
        return

    if not owner.inbox_open:
        await message.answer(texts.INVALID_LINK, reply_markup=inline.main_menu())
        return

    await enter_compose_mode(
        message=message,
        state=state,
        owner_username=owner.username,
        token=owner.public_token,
        limit=services.settings.max_message_length,
    )


@router.message(CommandStart())
async def start_plain(message: Message, state: FSMContext, user: User, services: Services) -> None:
    await state.clear()
    await message.answer(
        texts.WELCOME.format(link=services.users.personal_link(user)),
        reply_markup=inline.main_menu(),
    )
