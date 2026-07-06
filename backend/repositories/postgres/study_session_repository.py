import uuid
from datetime import datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from db.models.recall.study_session import StudySessionModel
from domain.entities.study_session_record import StudySessionRecord
from domain.interfaces.study_session_repository import IStudySessionRepository


def _to_entity(model: StudySessionModel) -> StudySessionRecord:
    return StudySessionRecord(
        id=model.id,
        user_id=model.user_id,
        topic_id=model.topic_id,
        studied_at=model.studied_at,
        study_hours=model.study_hours,
        created_at=model.created_at,
    )


class SqlAlchemyStudySessionRepository(IStudySessionRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def create(
        self,
        user_id: uuid.UUID,
        topic_id: str,
        studied_at: datetime | None = None,
        study_hours: float | None = None,
    ) -> StudySessionRecord:
        values = {
            "user_id": user_id,
            "topic_id": topic_id,
            "study_hours": study_hours,
        }
        if studied_at is not None:
            values["studied_at"] = studied_at

        model = StudySessionModel(**values)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def list_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> list[StudySessionRecord]:
        result = await self._session.execute(
            select(StudySessionModel)
            .where(StudySessionModel.user_id == user_id, StudySessionModel.topic_id == topic_id)
            .order_by(StudySessionModel.studied_at)
        )
        return [_to_entity(model) for model in result.scalars().all()]

    async def delete_by_user(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(StudySessionModel).where(StudySessionModel.user_id == user_id))
        await self._session.flush()
