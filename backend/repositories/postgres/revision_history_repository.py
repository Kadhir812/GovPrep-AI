import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.recall.revision_history import RevisionHistoryModel
from domain.entities.revision_record import RevisionRecord
from domain.interfaces.revision_history_repository import IRevisionHistoryRepository


def _to_entity(model: RevisionHistoryModel) -> RevisionRecord:
    return RevisionRecord(
        id=model.id,
        user_id=model.user_id,
        topic_id=model.topic_id,
        revised_at=model.revised_at,
        accuracy=model.accuracy,
        confidence=model.confidence,
        created_at=model.created_at,
    )


class SqlAlchemyRevisionHistoryRepository(IRevisionHistoryRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def list_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> list[RevisionRecord]:
        result = await self._session.execute(
            select(RevisionHistoryModel)
            .where(RevisionHistoryModel.user_id == user_id, RevisionHistoryModel.topic_id == topic_id)
            .order_by(RevisionHistoryModel.revised_at)
        )
        return [_to_entity(model) for model in result.scalars().all()]

    async def create(
        self, user_id: uuid.UUID, topic_id: str, accuracy: float, confidence: float | None = None
    ) -> RevisionRecord:
        model = RevisionHistoryModel(
            user_id=user_id, topic_id=topic_id, accuracy=accuracy, confidence=confidence
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete_by_user(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(RevisionHistoryModel).where(RevisionHistoryModel.user_id == user_id))
        await self._session.flush()
