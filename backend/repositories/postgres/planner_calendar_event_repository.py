import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.orchestrator import PlannerCalendarEventNotFoundError
from db.models.orchestrator.planner_calendar_event import PlannerCalendarEventModel
from domain.entities.planner_calendar_event_record import PlannerCalendarEventRecord
from domain.interfaces.planner_calendar_event_repository import IPlannerCalendarEventRepository


def _to_entity(model: PlannerCalendarEventModel) -> PlannerCalendarEventRecord:
    return PlannerCalendarEventRecord(
        id=model.id,
        study_plan_id=model.study_plan_id,
        daily_plan_id=model.daily_plan_id,
        task_index=model.task_index,
        user_id=model.user_id,
        calendar_event_id=model.calendar_event_id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyPlannerCalendarEventRepository(IPlannerCalendarEventRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_daily_plan_and_task(
        self, daily_plan_id: uuid.UUID, task_index: int
    ) -> PlannerCalendarEventRecord | None:
        result = await self._session.execute(
            select(PlannerCalendarEventModel).where(
                PlannerCalendarEventModel.daily_plan_id == daily_plan_id,
                PlannerCalendarEventModel.task_index == task_index,
            )
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list_by_study_plan_id(self, study_plan_id: uuid.UUID) -> list[PlannerCalendarEventRecord]:
        result = await self._session.execute(
            select(PlannerCalendarEventModel).where(PlannerCalendarEventModel.study_plan_id == study_plan_id)
        )
        return [_to_entity(model) for model in result.scalars().all()]

    async def create(
        self,
        study_plan_id: uuid.UUID,
        daily_plan_id: uuid.UUID,
        task_index: int,
        user_id: uuid.UUID,
        calendar_event_id: str,
    ) -> PlannerCalendarEventRecord:
        model = PlannerCalendarEventModel(
            study_plan_id=study_plan_id,
            daily_plan_id=daily_plan_id,
            task_index=task_index,
            user_id=user_id,
            calendar_event_id=calendar_event_id,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update(self, record: PlannerCalendarEventRecord) -> PlannerCalendarEventRecord:
        model = await self._session.get(PlannerCalendarEventModel, record.id)
        if model is None:
            raise PlannerCalendarEventNotFoundError(f"Planner calendar event {record.id} not found")

        model.calendar_event_id = record.calendar_event_id

        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete_by_study_plan_id(self, study_plan_id: uuid.UUID) -> None:
        await self._session.execute(
            delete(PlannerCalendarEventModel).where(PlannerCalendarEventModel.study_plan_id == study_plan_id)
        )
        await self._session.flush()
