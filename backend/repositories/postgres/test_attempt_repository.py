import uuid
from datetime import datetime, timezone

from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.test_attempt import TestAttemptNotFoundError
from db.models.test_agent.test_attempt import TestAttemptModel
from domain.entities.test_attempt import TEST_ATTEMPT_STATUS_COMPLETED, TestAttempt
from domain.interfaces.test_attempt_repository import ITestAttemptRepository


def _to_entity(model: TestAttemptModel) -> TestAttempt:
    return TestAttempt(
        id=model.id,
        test_id=model.test_id,
        user_id=model.user_id,
        status=model.status,
        started_at=model.started_at,
        completed_at=model.completed_at,
    )


class SqlAlchemyTestAttemptRepository(ITestAttemptRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, test_id: uuid.UUID, user_id: uuid.UUID) -> TestAttempt:
        model = TestAttemptModel(test_id=test_id, user_id=user_id)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def mark_completed(self, test_attempt_id: uuid.UUID) -> TestAttempt:
        model = await self._session.get(TestAttemptModel, test_attempt_id)
        if model is None:
            raise TestAttemptNotFoundError(f"Test attempt {test_attempt_id} not found")
        model.status = TEST_ATTEMPT_STATUS_COMPLETED
        model.completed_at = datetime.now(timezone.utc)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def get_by_id(self, test_attempt_id: uuid.UUID) -> TestAttempt | None:
        model = await self._session.get(TestAttemptModel, test_attempt_id)
        return _to_entity(model) if model is not None else None
