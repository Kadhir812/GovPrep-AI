from sqlalchemy.ext.asyncio import AsyncSession

from db.models.test_agent.test import TestModel
from domain.entities.test import Test
from domain.interfaces.test_repository import ITestRepository


def _to_entity(model: TestModel) -> Test:
    return Test(
        id=model.id,
        title=model.title,
        topic=model.topic,
        total_questions=model.total_questions,
        created_at=model.created_at,
    )


class SqlAlchemyTestRepository(ITestRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(self, title: str, topic: str | None, total_questions: int) -> Test:
        model = TestModel(title=title, topic=topic, total_questions=total_questions)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)
