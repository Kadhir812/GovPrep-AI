import uuid

from sqlalchemy.ext.asyncio import AsyncSession

from db.models.planner.plan_status import PlanStatusModel
from domain.interfaces.plan_status_repository import IPlanStatusRepository


class SqlAlchemyPlanStatusRepository(IPlanStatusRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def append(self, study_plan_id: uuid.UUID, status: str) -> None:
        self._session.add(PlanStatusModel(study_plan_id=study_plan_id, status=status))
        await self._session.flush()
