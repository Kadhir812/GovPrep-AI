import uuid
from abc import ABC, abstractmethod
from datetime import date

from domain.entities.study_plan import StudyPlan


class IStudyPlanRepository(ABC):
    @abstractmethod
    async def create(
        self, user_id: uuid.UUID, exam_date: date, daily_hours: float, subjects: tuple[str, ...], status: str
    ) -> StudyPlan: ...

    @abstractmethod
    async def get_by_id(self, plan_id: uuid.UUID) -> StudyPlan | None: ...

    @abstractmethod
    async def update_status(self, plan_id: uuid.UUID, status: str) -> StudyPlan: ...

    @abstractmethod
    async def delete(self, plan_id: uuid.UUID) -> None:
        """Delete this plan's own row. Raises PlanNotFoundError for an
        unknown id, same as update_status. Callers are responsible for
        deleting this plan's daily/weekly/monthly children first (see
        ApprovalService's explicit-delete convention in regenerate()) -
        this method only ever touches study_plans."""
