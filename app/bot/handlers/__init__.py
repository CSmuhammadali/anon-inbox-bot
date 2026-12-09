"""Router registry.

Order matters: specific routers first, the catch-all fallback last.
"""

from aiogram import Router

from app.bot.handlers import admin, compose, conversation, errors, fallback, menu, start


def build_router() -> Router:
    root = Router(name="root")
    root.include_routers(
        start.router,
        menu.router,
        conversation.router,
        compose.router,
        admin.router,
        fallback.router,
    )
    return root


__all__ = ["build_router", "errors"]
