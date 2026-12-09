"""Typed callback data.

`ref` fields only ever carry opaque public ids, never database ids or Telegram
ids, and the receiving handler re-authorizes every reference server-side.
"""

from __future__ import annotations

from aiogram.filters.callback_data import CallbackData


class NavCB(CallbackData, prefix="nav"):
    action: str  # home | link | messages | settings | help | cancel


class MsgCB(CallbackData, prefix="m"):
    action: str  # open | reply | report | delete | block
    ref: str


class SettingsCB(CallbackData, prefix="st"):
    action: str  # toggle_inbox | toggle_notify | rotate | rotate_confirm


class AdminCB(CallbackData, prefix="adm"):
    action: str  # menu | stats | reports | broadcast | health | ban | dismiss | confirm | abort
    ref: str = "-"
    offset: int = 0


class ComposeCB(CallbackData, prefix="c"):
    """Re-enter compose mode for an inbox the user already has the link of."""

    token: str
