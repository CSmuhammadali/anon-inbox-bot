from __future__ import annotations

from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Block


class BlockRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def exists(self, *, blocker_user_id: int, blocked_user_id: int) -> bool:
        stmt = select(Block.id).where(
            Block.blocker_user_id == blocker_user_id, Block.blocked_user_id == blocked_user_id
        )
        return await self._session.scalar(stmt) is not None

    async def add(self, *, blocker_user_id: int, blocked_user_id: int) -> None:
        if await self.exists(blocker_user_id=blocker_user_id, blocked_user_id=blocked_user_id):
            return  # idempotent
        self._session.add(Block(blocker_user_id=blocker_user_id, blocked_user_id=blocked_user_id))
        try:
            await self._session.flush()
        except IntegrityError:  # concurrent insert of the same pair
            await self._session.rollback()

    async def remove(self, *, blocker_user_id: int, blocked_user_id: int) -> None:
        await self._session.execute(
            delete(Block).where(
                Block.blocker_user_id == blocker_user_id, Block.blocked_user_id == blocked_user_id
            )
        )
        await self._session.flush()
