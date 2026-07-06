import uuid
from abc import ABC, abstractmethod

from domain.entities.daily_plan_record import DailyPlanRecord
from domain.entities.study_schedule import PlannedDay


class IDailyPlanRepository(ABC):
    @abstractmethod
    async def create_many(self, study_plan_id: uuid.UUID, days: tuple[PlannedDay, ...]) -> None: ...

    @abstractmethod
    async def delete_by_study_plan_id(self, study_plan_id: uuid.UUID) -> None: ...

    @abstractmethod
    async def list_by_study_plan_id(self, study_plan_id: uuid.UUID) -> list[DailyPlanRecord]:
        """Every daily_plans row for this plan, ordered by plan_date - the
        read side create_many never had a counterpart for (see
        planner-agent.md's known gap: no reads beyond get_by_id on the
        period repositories). Added for the Planner-Calendar integration,
        which needs the actual persisted tasks back after approval."""
