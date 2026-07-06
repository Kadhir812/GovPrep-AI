import uuid

from sqlalchemy import delete
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.planner.weekly_plan import WeeklyPlanModel
from domain.entities.study_schedule import WeeklyMilestone
from domain.interfaces.weekly_plan_repository import IWeeklyPlanRepository


class SqlAlchemyWeeklyPlanRepository(IWeeklyPlanRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create_many(self, study_plan_id: uuid.UUID, milestones: tuple[WeeklyMilestone, ...]) -> None:
        if not milestones:
            return

        self._session.add_all(
            WeeklyPlanModel(
                study_plan_id=study_plan_id,
                week_start=milestone.week_start,
                goals=[
                    {
                        "week_number": milestone.week_number,
                        "week_end": milestone.week_end.isoformat(),
                        "subjects": list(milestone.subjects),
                        "revision_day": milestone.revision_day.isoformat() if milestone.revision_day else None,
                        "mock_test_day": milestone.mock_test_day.isoformat() if milestone.mock_test_day else None,
                        "total_study_hours": milestone.total_study_hours,
                    }
                ],
            )
            for milestone in milestones
        )
        await self._session.flush()

    async def delete_by_study_plan_id(self, study_plan_id: uuid.UUID) -> None:
        await self._session.execute(delete(WeeklyPlanModel).where(WeeklyPlanModel.study_plan_id == study_plan_id))
