"""Telegram-based admin panel.

Access is decided exclusively by ADMIN_IDS from configuration and is checked on
*every* message and callback, not just on entry.
"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import asdict

from aiogram import Bot, F, Router
from aiogram.filters import Command, CommandObject
from aiogram.fsm.context import FSMContext
from aiogram.types import CallbackQuery, Message
from sqlalchemy import text as sql_text

from app.bot import texts
from app.bot.filters import IsAdmin
from app.bot.handlers.common import edit_or_send
from app.bot.keyboards import inline
from app.bot.keyboards.callbacks import AdminCB
from app.bot.states import AdminStates
from app.core.config import Settings
from app.db.models import User
from app.services.container import Services
from app.services.errors import DomainError

logger = logging.getLogger("bot.admin")

router = Router(name="admin")
# Both filters are applied to the whole router: no admin handler can be reached
# by a normal user even if they guess the callback payload.
router.message.filter(IsAdmin())
router.callback_query.filter(IsAdmin())


@router.message(Command("admin"))
async def cmd_admin(message: Message, state: FSMContext) -> None:
    await state.clear()
    await message.answer(texts.ADMIN_MENU, reply_markup=inline.admin_menu())


@router.message(Command("ban"))
async def cmd_ban(message: Message, command: CommandObject, user: User, services: Services) -> None:
    """/ban <public_token> [reason] — the public token is the only user handle."""
    parts = (command.args or "").split(maxsplit=1)
    if not parts:
        await message.answer("Usage: <code>/ban &lt;public_token&gt; [reason]</code>")
        return
    try:
        target = await services.moderation.ban(
            moderator=user, user_ref=parts[0], reason=parts[1] if len(parts) > 1 else None
        )
    except DomainError:
        await message.answer(texts.EXPIRED_ACTION)
        return
    await services.commit()
    await message.answer(texts.ADMIN_ACTION_DONE if target else "User not found.")


@router.message(Command("unban"))
async def cmd_unban(message: Message, command: CommandObject, user: User, services: Services) -> None:
    ref = (command.args or "").strip()
    if not ref:
        await message.answer("Usage: <code>/unban &lt;public_token&gt;</code>")
        return
    try:
        target = await services.moderation.unban(moderator=user, user_ref=ref)
    except DomainError:
        await message.answer(texts.EXPIRED_ACTION)
        return
    await services.commit()
    await message.answer(texts.ADMIN_ACTION_DONE if target else "User not found.")


@router.message(Command("whois"))
async def cmd_whois(message: Message, command: CommandObject, services: Services) -> None:
    """/whois <public_token> — real name/username/id for one user.

    Admin-only, same as /dms: it deliberately shows the Telegram identity the
    rest of the bot keeps hidden.
    """
    token = (command.args or "").strip()
    if not token:
        await message.answer("Usage: <code>/whois &lt;public_token&gt;</code>")
        return
    target = await services.users.get_by_public_token(token)
    if target is None:
        await message.answer("User not found.")
        return
    name = texts.display_name(
        first_name=target.first_name, last_name=target.last_name, username=target.username
    )
    await message.answer(
        texts.ADMIN_WHOIS.format(
            name=name,
            telegram_id=target.telegram_user_id,
            token=texts.esc(target.public_token),
            banned="yes" if target.is_banned else "no",
            joined=texts.fmt_time(target.created_at),
        )
    )


@router.message(Command("users"))
async def cmd_users(message: Message, command: CommandObject, services: Services) -> None:
    """/users [limit] — recent users with name/username/token, newest first."""
    limit = 20
    arg = (command.args or "").strip()
    if arg.isdigit():
        limit = min(int(arg), 50)
    users = await services.users.list_recent(limit=limit)
    if not users:
        await message.answer("No users yet.")
        return
    lines = [f"👥 <b>{len(users)} most recent users</b>", ""]
    for u in users:
        name = texts.display_name(first_name=u.first_name, last_name=u.last_name, username=u.username)
        tag = " 🚫" if u.is_banned else ""
        lines.append(f"{name}{tag} · <code>{texts.esc(u.public_token)}</code>")
    await message.answer("\n".join(lines))


@router.message(Command("dms"))
async def cmd_dms(message: Message, command: CommandObject, user: User, services: Services) -> None:
    """/dms <public_token> [limit] — full transcript for one user, both directions.

    Debug-only: bypasses the anonymity the bot enforces everywhere else. See
    ModerationService.view_user_messages for why this must stay admin-gated.
    """
    parts = (command.args or "").split()
    if not parts:
        await message.answer("Usage: <code>/dms &lt;public_token&gt; [limit]</code>")
        return
    limit = 20
    if len(parts) > 1 and parts[1].isdigit():
        limit = min(int(parts[1]), 50)

    try:
        result = await services.moderation.view_user_messages(
            moderator=user, user_ref=parts[0], limit=limit
        )
    except DomainError:
        await message.answer(texts.EXPIRED_ACTION)
        return
    if result is None:
        await message.answer("User not found.")
        return

    target, cards = result
    name = texts.display_name(
        first_name=target.first_name, last_name=target.last_name, username=target.username
    )
    header = texts.ADMIN_DMS_HEADER.format(name=name, token=texts.esc(target.public_token))
    if not cards:
        await message.answer(header + "\n\nNo messages.")
        return

    lines = [header, ""]
    for card in cards:
        arrow = "→" if card.direction == "sent" else "←"
        counterpart = texts.esc(card.counterpart_token[:10]) if card.counterpart_token else "—"
        tag = " (deleted)" if card.deleted else ""
        lines.append(
            f"{arrow} <code>{counterpart}</code> · {texts.fmt_time(card.created_at)}{tag}\n"
            f"{texts.esc(card.content) if card.content else f'[{card.message_type}]'}"
        )
    await message.answer("\n\n".join(lines))


@router.callback_query(AdminCB.filter(F.action == "menu"))
async def admin_menu(callback: CallbackQuery, state: FSMContext) -> None:
    await state.clear()
    await edit_or_send(callback, texts.ADMIN_MENU, inline.admin_menu())
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action == "stats"))
async def admin_stats(callback: CallbackQuery, services: Services) -> None:
    stats = await services.stats.collect()
    await edit_or_send(callback, texts.ADMIN_STATS.format(**asdict(stats)), inline.admin_back())
    await callback.answer()


async def _render_report(callback: CallbackQuery, services: Services, offset: int) -> None:
    cards = await services.moderation.pending_reports(limit=1, offset=max(0, offset))
    if not cards:
        await edit_or_send(callback, texts.ADMIN_NO_REPORTS, inline.admin_back())
        return
    card = cards[0]
    body = texts.ADMIN_REPORT_CARD.format(
        public_id=texts.esc(card.public_id[:8]),
        conversation_ref=texts.esc(card.conversation_ref),
        offender_ref=texts.esc(card.offender_ref),
        banned=" (already banned)" if card.offender_banned else "",
        reason=texts.esc(card.reason or "—"),
        created_at=texts.fmt_time(card.created_at),
        content=texts.esc(card.content or "—"),
    )
    await edit_or_send(callback, body, inline.admin_report_actions(card.public_id, offset=offset))


@router.callback_query(AdminCB.filter(F.action == "reports"))
async def admin_reports(callback: CallbackQuery, callback_data: AdminCB, services: Services) -> None:
    await _render_report(callback, services, callback_data.offset)
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action.in_({"ban", "dismiss"})))
async def admin_resolve_report(
    callback: CallbackQuery, callback_data: AdminCB, user: User, services: Services
) -> None:
    try:
        await services.moderation.resolve_report(
            moderator=user, report_public_id=callback_data.ref, action=callback_data.action
        )
    except DomainError:
        await callback.answer(texts.EXPIRED_ACTION, show_alert=True)
        return
    await services.commit()
    await callback.answer(texts.ADMIN_ACTION_DONE)
    # refresh the card in place; the query has already been answered above
    await _render_report(callback, services, offset=0)


@router.callback_query(AdminCB.filter(F.action == "banned"))
async def admin_banned(callback: CallbackQuery, services: Services) -> None:
    users = await services.moderation.list_banned(limit=10)
    if not users:
        await edit_or_send(callback, texts.ADMIN_NO_BANNED, inline.admin_back())
    else:
        await edit_or_send(callback, texts.ADMIN_BANNED_LIST, inline.admin_banned_list(users))
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action == "unban"))
async def admin_unban(
    callback: CallbackQuery, callback_data: AdminCB, user: User, services: Services
) -> None:
    try:
        await services.moderation.unban(moderator=user, user_ref=callback_data.ref)
    except DomainError:
        await callback.answer(texts.EXPIRED_ACTION, show_alert=True)
        return
    await services.commit()
    await callback.answer(texts.ADMIN_ACTION_DONE)
    users = await services.moderation.list_banned(limit=10)
    if users:
        await edit_or_send(callback, texts.ADMIN_BANNED_LIST, inline.admin_banned_list(users))
    else:
        await edit_or_send(callback, texts.ADMIN_NO_BANNED, inline.admin_back())


@router.callback_query(AdminCB.filter(F.action == "health"))
async def admin_health(callback: CallbackQuery, services: Services, redis=None) -> None:
    try:
        await services.session.execute(sql_text("SELECT 1"))
        database = "✅ ok"
    except Exception:  # pragma: no cover - failure path
        logger.exception("database health check failed")
        database = "❌ unavailable"

    if redis is None:
        redis_state = "➖ not configured"
    else:
        try:
            await redis.ping()
            redis_state = "✅ ok"
        except Exception:  # pragma: no cover - failure path
            redis_state = "❌ unavailable"

    await edit_or_send(
        callback,
        texts.ADMIN_HEALTH.format(
            database=database, redis=redis_state, environment=texts.esc(services.settings.environment)
        ),
        inline.admin_back(),
    )
    await callback.answer()


@router.callback_query(AdminCB.filter(F.action == "broadcast"))
async def admin_broadcast_start(callback: CallbackQuery, state: FSMContext) -> None:
    await state.set_state(AdminStates.waiting_for_broadcast)
    await edit_or_send(callback, texts.ADMIN_BROADCAST_PROMPT, inline.admin_back())
    await callback.answer()


@router.message(AdminStates.waiting_for_broadcast, F.text)
async def admin_broadcast_preview(message: Message, state: FSMContext) -> None:
    await state.update_data(broadcast=message.text)
    await state.set_state(AdminStates.confirming_broadcast)
    await message.answer(
        texts.ADMIN_BROADCAST_CONFIRM.format(preview=texts.esc(message.text or "")),
        reply_markup=inline.admin_broadcast_confirm(),
    )


@router.callback_query(AdminStates.confirming_broadcast, AdminCB.filter(F.action == "confirm"))
async def admin_broadcast_send(
    callback: CallbackQuery, state: FSMContext, services: Services, settings: Settings, bot: Bot
) -> None:
    data = await state.get_data()
    body = data.get("broadcast")
    await state.clear()
    if not body:
        await edit_or_send(callback, texts.EXPIRED_ACTION, inline.admin_back())
        await callback.answer()
        return

    await callback.answer("Broadcasting…")
    sent = failed = 0
    async for telegram_id in services.users.iter_active_telegram_ids():
        try:
            await bot.send_message(telegram_id, body)
            sent += 1
        except Exception:
            failed += 1
        if (sent + failed) % settings.broadcast_chunk_size == 0:
            await asyncio.sleep(settings.broadcast_pause_seconds)
    await edit_or_send(
        callback, texts.ADMIN_BROADCAST_RESULT.format(sent=sent, failed=failed), inline.admin_back()
    )
