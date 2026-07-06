import uuid
from datetime import date

from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.planner import PlanNotFoundError
from db.models.planner.study_plan import StudyPlanModel
from domain.entities.study_plan import StudyPlan
from domain.interfaces.study_plan_repository import IStudyPlanRepository


def _to_entity(model: StudyPlanModel) -> StudyPlan:
    return StudyPlan(
        id=model.id,
        user_id=model.user_id,
        exam_date=model.exam_date,
        daily_hours=model.daily_hours,
        subjects=tuple(model.subjects),
        status=model.status,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyStudyPlanRepository(IStudyPlanRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self, user_id: uuid.UUID, exam_date: date, daily_hours: float, subjects: tuple[str, ...], status: str
    ) -> StudyPlan:
        model = StudyPlanModel(
            user_id=user_id,
            exam_date=exam_date,
            daily_hours=daily_hours,
            subjects=list(subjects),
            status=status,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get_by_id(self, plan_id: uuid.UUID) -> StudyPlan | None:
        model = await self._session.get(StudyPlanModel, plan_id)
        return _to_entity(model) if model is not None else None

    async def update_status(self, plan_id: uuid.UUID, status: str) -> StudyPlan:
        model = await self._session.get(StudyPlanModel, plan_id)
        if model is None:
            raise PlanNotFoundError(f"Study plan {plan_id} not found")
        model.status = status
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete(self, plan_id: uuid.UUID) -> None:
        model = await self._session.get(StudyPlanModel, plan_id)
        if model is None:
            raise PlanNotFoundError(f"Study plan {plan_id} not found")
        await self._session.delete(model)
        await self._session.flush()
