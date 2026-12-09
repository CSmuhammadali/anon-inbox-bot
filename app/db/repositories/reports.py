from __future__ import annotations

from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.security import generate_public_id
from app.db.models import Report, ReportStatus


class ReportRepository:
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_public_id(self, public_id: str) -> Report | None:
        stmt = select(Report).where(Report.public_id == public_id)
        return await self._session.scalar(stmt)

    async def find_by_message_and_reporter(self, message_id: int, reporter_user_id: int) -> Report | None:
        stmt = select(Report).where(
            Report.message_id == message_id, Report.reporter_user_id == reporter_user_id
        )
        return await self._session.scalar(stmt)

    async def create(
        self,
        *,
        message_id: int | None,
        conversation_id: int,
        reporter_user_id: int,
        reported_user_id: int,
        reason: str | None,
    ) -> Report:
        report = Report(
            public_id=generate_public_id(),
            message_id=message_id,
            conversation_id=conversation_id,
            reporter_user_id=reporter_user_id,
            reported_user_id=reported_user_id,
            reason=reason,
            status=ReportStatus.PENDING,
        )
        self._session.add(report)
        await self._session.flush()
        return report

    async def list_by_status(
        self, status: ReportStatus = ReportStatus.PENDING, *, limit: int = 10, offset: int = 0
    ) -> list[Report]:
        stmt = (
            select(Report)
            .where(Report.status == status)
            .order_by(Report.created_at.asc(), Report.id.asc())
            .limit(limit)
            .offset(offset)
        )
        return list(await self._session.scalars(stmt))

    async def resolve(
        self, report: Report, *, status: ReportStatus, resolved_by_user_id: int | None
    ) -> Report:
        report.status = status
        report.resolved_at = datetime.now(tz=UTC)
        report.resolved_by_user_id = resolved_by_user_id
        await self._session.flush()
        return report

    async def count(self, *, status: ReportStatus | None = None) -> int:
        stmt = select(func.count(Report.id))
        if status is not None:
            stmt = stmt.where(Report.status == status)
        return int(await self._session.scalar(stmt) or 0)
