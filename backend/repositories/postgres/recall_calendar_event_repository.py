import uuid

from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from core.exceptions.orchestrator import RecallCalendarEventNotFoundError
from db.models.orchestrator.recall_calendar_event import RecallCalendarEventModel
from domain.entities.recall_calendar_event_record import RecallCalendarEventRecord
from domain.interfaces.recall_calendar_event_repository import IRecallCalendarEventRepository


def _to_entity(model: RecallCalendarEventModel) -> RecallCalendarEventRecord:
    return RecallCalendarEventRecord(
        id=model.id,
        user_id=model.user_id,
        topic_id=model.topic_id,
        calendar_event_id=model.calendar_event_id,
        created_at=model.created_at,
        updated_at=model.updated_at,
    )


class SqlAlchemyRecallCalendarEventRepository(IRecallCalendarEventRepository):
    def __init__(self, session: AsyncSession) -> None:
        self._session = session

    async def get_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> RecallCalendarEventRecord | None:
        result = await self._session.execute(
            select(RecallCalendarEventModel).where(
                RecallCalendarEventModel.user_id == user_id, RecallCalendarEventModel.topic_id == topic_id
            )
        )
        model = result.scalar_one_or_none()
        return _to_entity(model) if model is not None else None

    async def create(self, user_id: uuid.UUID, topic_id: str, calendar_event_id: str) -> RecallCalendarEventRecord:
        model = RecallCalendarEventModel(user_id=user_id, topic_id=topic_id, calendar_event_id=calendar_event_id)
        self._session.add(model)
        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def update(self, record: RecallCalendarEventRecord) -> RecallCalendarEventRecord:
        model = await self._session.get(RecallCalendarEventModel, record.id)
        if model is None:
            raise RecallCalendarEventNotFoundError(f"Recall calendar event {record.id} not found")

        model.calendar_event_id = record.calendar_event_id

        await self._session.flush()
        await self._session.refresh(model)
        return _to_entity(model)

    async def delete_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> None:
        await self._session.execute(
            delete(RecallCalendarEventModel).where(
                RecallCalendarEventModel.user_id == user_id, RecallCalendarEventModel.topic_id == topic_id
            )
        )
        await self._session.flush()

    async def list_by_user_id(self, user_id: uuid.UUID) -> list[RecallCalendarEventRecord]:
        result = await self._session.execute(
            select(RecallCalendarEventModel).where(RecallCalendarEventModel.user_id == user_id)
        )
        return [_to_entity(model) for model in result.scalars().all()]

    async def delete_by_user_id(self, user_id: uuid.UUID) -> None:
        await self._session.execute(delete(RecallCalendarEventModel).where(RecallCalendarEventModel.user_id == user_id))
        await self._session.flush()
