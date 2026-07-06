import uuid
from abc import ABC, abstractmethod

from domain.entities.planner_calendar_event_record import PlannerCalendarEventRecord


class IPlannerCalendarEventRepository(ABC):
    @abstractmethod
    async def get_by_daily_plan_and_task(
        self, daily_plan_id: uuid.UUID, task_index: int
    ) -> PlannerCalendarEventRecord | None: ...

    @abstractmethod
    async def list_by_study_plan_id(self, study_plan_id: uuid.UUID) -> list[PlannerCalendarEventRecord]: ...

    @abstractmethod
    async def create(
        self,
        study_plan_id: uuid.UUID,
        daily_plan_id: uuid.UUID,
        task_index: int,
        user_id: uuid.UUID,
        calendar_event_id: str,
    ) -> PlannerCalendarEventRecord: ...

    @abstractmethod
    async def update(self, record: PlannerCalendarEventRecord) -> PlannerCalendarEventRecord:
        """Write calendar_event_id back by id - the whole-record contract,
        same rationale as IRecallCalendarEventRepository.update. Identity
        fields and created_at are never written; updated_at bumps in the
        database. Raises PlannerCalendarEventNotFoundError for an unknown
        id."""

    @abstractmethod
    async def delete_by_study_plan_id(self, study_plan_id: uuid.UUID) -> None: ...
