import uuid
from datetime import date, datetime

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.recall import RecallScheduleNotFoundError
from db.models.recall.recall_schedule import RecallScheduleModel
from domain.entities.recall_schedule_record import RecallScheduleRecord
from domain.interfaces.recall_schedule_repository import IRecallScheduleRepository


def _to_entity(model: RecallScheduleModel) -> RecallScheduleRecord:
    return RecallScheduleRecord(
        id=model.id,
        user_id=model.user_id,
        topic_id=model.topic_id,
        last_studied=model.last_studied,
        last_revision=model.last_revision,
        next_revision=model.next_revision,
        accuracy=model.accuracy,
        confidence=model.confidence,
        missed_count=model.missed_count,
        difficulty=model.difficulty,
        status=model.status,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyRecallScheduleRepository(IRecallScheduleRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> RecallScheduleRecord | None:
        result = await self._session.execute(
            select(RecallScheduleModel).where(
                RecallScheduleModel.user_id == user_id, RecallScheduleModel.topic_id == topic_id
            )
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def create(
        self,
        user_id: uuid.UUID,
        topic_id: str,
        last_studied: datetime,
        next_revision: date,
        last_revision: datetime | None = None,
        accuracy: float | None = None,
        confidence: float | None = None,
        missed_count: int = 0,
        difficulty: str | None = None,
        status: str = "pending",
    ) -> RecallScheduleRecord:
        model = RecallScheduleModel(
            user_id=user_id,
            topic_id=topic_id,
            last_studied=last_studied,
            last_revision=last_revision,
            next_revision=next_revision,
            accuracy=accuracy,
            confidence=confidence,
            missed_count=missed_count,
            difficulty=difficulty,
            status=status,
        )
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update(self, schedule: RecallScheduleRecord) -> RecallScheduleRecord:
        model = await self._session.get(RecallScheduleModel, schedule.id)
        if model is None:
            raise RecallScheduleNotFoundError(f"Recall schedule {schedule.id} not found")

        model.last_studied = schedule.last_studied
        model.last_revision = schedule.last_revision
        model.next_revision = schedule.next_revision
        model.accuracy = schedule.accuracy
        model.confidence = schedule.confidence
        model.missed_count = schedule.missed_count
        model.difficulty = schedule.difficulty
        model.status = schedule.status

        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete_by_user(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(RecallScheduleModel).where(RecallScheduleModel.user_id == user_id))
        await self._session.flush()
