import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.planner.monthly_plan import MonthlyPlanModel
from domain.entities.study_schedule import MonthlyMilestone
from domain.interfaces.monthly_plan_repository import IMonthlyPlanRepository


class SqlAlchemyMonthlyPlanRepository(IMonthlyPlanRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(self, study_plan_id: uuid.UUID, milestones: tuple[MonthlyMilestone, ...]) -> None:
        if not milestones:
            return

        self._session.add_all(
            MonthlyPlanModel(
                study_plan_id=study_plan_id,
                month_start=milestone.month_start,
                goals=[
                    {
                        "subjects": list(milestone.subjects),
                        "total_study_hours": milestone.total_study_hours,
                    }
                ],
            )
            for milestone in milestones
        )
        await self._session.flush()

    async def delete_by_study_plan_id(self, study_plan_id: uuid.UUID) -> None:
        await self._session.execute(delete(MonthlyPlanModel).where(MonthlyPlanModel.study_plan_id == study_plan_id))
