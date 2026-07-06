import uuid
from abc import ABC, abstractmethod

from domain.entities.study_schedule import MonthlyMilestone


class IMonthlyPlanRepository(ABC):
    @abstractmethod
    async def create_many(self, study_plan_id: uuid.UUID, milestones: tuple[MonthlyMilestone, ...]) -> None: ...

    @abstractmethod
    async def delete_by_study_plan_id(self, study_plan_id: uuid.UUID) -> None: ...
