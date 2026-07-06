import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.planner.daily_plan import DailyPlanModel
from domain.entities.daily_plan_record import DailyPlanRecord
from domain.entities.study_schedule import PlannedDay
from domain.interfaces.daily_plan_repository import IDailyPlanRepository


def _to_entity(model: DailyPlanModel) -> DailyPlanRecord:
    return DailyPlanRecord(
        id=model.id,
        study_plan_id=model.study_plan_id,
        plan_date=model.plan_date,
        tasks=model.tasks,
        status=model.status,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyDailyPlanRepository(IDailyPlanRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(self, study_plan_id: uuid.UUID, days: tuple[PlannedDay, ...]) -> None:
        if not days:
            return

        self._session.add_all(
            DailyPlanModel(
                study_plan_id=study_plan_id,
                plan_date=day.plan_date,
                # One task item per day in this schedule shape - JSONB holds
                # only JSON-serializable primitives, hence no date objects.
                tasks=[{"type": day.day_type, "subject": day.subject, "hours": day.hours}],
            )
            for day in days
        )
        await self._session.flush()

    async def delete_by_study_plan_id(self, study_plan_id: uuid.UUID) -> None:
        await self._session.execute(delete(DailyPlanModel).where(DailyPlanModel.study_plan_id == study_plan_id))

    async def list_by_study_plan_id(self, study_plan_id: uuid.UUID) -> list[DailyPlanRecord]:
        result = await self._session.execute(
            select(DailyPlanModel)
            .where(DailyPlanModel.study_plan_id == study_plan_id)
            .order_by(DailyPlanModel.plan_date)
        )
        return [_to_entity(model) for model in result.scalars()]
