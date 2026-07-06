import uuid
from datetime import date

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.progress import DailyStatisticNotFoundError
from db.models.progress.daily_statistic import DailyStatisticModel
from domain.entities.daily_statistic_record import DailyStatisticRecord
from domain.interfaces.daily_statistic_repository import IDailyStatisticRepository


def _to_entity(model: DailyStatisticModel) -> DailyStatisticRecord:
    return DailyStatisticRecord(
        id=model.id,
        user_id=model.user_id,
        stat_date=model.stat_date,
        study_hours=model.study_hours,
        average_score=model.average_score,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyDailyStatisticRepository(IDailyStatisticRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user_and_date(self, user_id: uuid.UUID, stat_date: date) -> DailyStatisticRecord | None:
        result = await self._session.execute(
            select(DailyStatisticModel).where(
                DailyStatisticModel.user_id == user_id, DailyStatisticModel.stat_date == stat_date
            )
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list_by_user(
        self, user_id: uuid.UUID, start_date: date | None = None, end_date: date | None = None
    ) -> list[DailyStatisticRecord]:
        query = select(DailyStatisticModel).where(DailyStatisticModel.user_id == user_id)
        if start_date is not None:
            query = query.where(DailyStatisticModel.stat_date >= start_date)
        if end_date is not None:
            query = query.where(DailyStatisticModel.stat_date <= end_date)

        result = await self._session.execute(query.order_by(DailyStatisticModel.stat_date))
        return [_to_entity(model) for model in result.scalars().all()]

    async def create(
        self,
        user_id: uuid.UUID,
        stat_date: date,
        study_hours: float = 0.0,
        average_score: float | None = None,
    ) -> DailyStatisticRecord:
        model = DailyStatisticModel(
            user_id=user_id,
            stat_date=stat_date,
            study_hours=study_hours,
            average_score=average_score,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update(self, statistic: DailyStatisticRecord) -> DailyStatisticRecord:
        model = await self._session.get(DailyStatisticModel, statistic.id)
        if model is None:
            raise DailyStatisticNotFoundError(f"Daily statistic {statistic.id} not found")

        model.study_hours = statistic.study_hours
        model.average_score = statistic.average_score

        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete_by_user(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(DailyStatisticModel).where(DailyStatisticModel.user_id == user_id))
        await self._session.flush()
