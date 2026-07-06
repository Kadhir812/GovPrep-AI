import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.progress import TopicProgressNotFoundError
from db.models.progress.topic_progress import TopicProgressModel
from domain.entities.topic_progress_record import TopicProgressRecord
from domain.interfaces.topic_progress_repository import ITopicProgressRepository


def _to_entity(model: TopicProgressModel) -> TopicProgressRecord:
    return TopicProgressRecord(
        id=model.id,
        user_id=model.user_id,
        topic_id=model.topic_id,
        study_hours=model.study_hours,
        completion=model.completion,
        average_score=model.average_score,
        last_studied=model.last_studied,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyTopicProgressRepository(ITopicProgressRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> TopicProgressRecord | None:
        result = await self._session.execute(
            select(TopicProgressModel).where(
                TopicProgressModel.user_id == user_id, TopicProgressModel.topic_id == topic_id
            )
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def list_by_user(self, user_id: uuid.UUID) -> list[TopicProgressRecord]:
        result = await self._session.execute(
            select(TopicProgressModel)
            .where(TopicProgressModel.user_id == user_id)
            .order_by(TopicProgressModel.topic_id)
        )
        return [_to_entity(model) for model in result.scalars().all()]

    async def create(
        self,
        user_id: uuid.UUID,
        topic_id: str,
        study_hours: float = 0.0,
        completion: float = 0.0,
        average_score: float | None = None,
        last_studied: datetime | None = None,
    ) -> TopicProgressRecord:
        model = TopicProgressModel(
            user_id=user_id,
            topic_id=topic_id,
            study_hours=study_hours,
            completion=completion,
            average_score=average_score,
            last_studied=last_studied,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update(self, progress: TopicProgressRecord) -> TopicProgressRecord:
        model = await self._session.get(TopicProgressModel, progress.id)
        if model is None:
            raise TopicProgressNotFoundError(f"Topic progress {progress.id} not found")

        model.study_hours = progress.study_hours
        model.completion = progress.completion
        model.average_score = progress.average_score
        model.last_studied = progress.last_studied

        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete_by_user(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(TopicProgressModel).where(TopicProgressModel.user_id == user_id))
        await self._session.flush()
