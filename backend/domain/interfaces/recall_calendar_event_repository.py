import uuid
from abc import ABC, abstractmethod

from domain.entities.recall_calendar_event_record import RecallCalendarEventRecord


class IRecallCalendarEventRepository(ABC):
    @abstractmethod
    async def get_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> RecallCalendarEventRecord | None: ...

    @abstractmethod
    async def create(
        self, user_id: uuid.UUID, topic_id: str, calendar_event_id: str
    ) -> RecallCalendarEventRecord: ...

    @abstractmethod
    async def update(self, record: RecallCalendarEventRecord) -> RecallCalendarEventRecord:
        """Write calendar_event_id back by id - the whole-record contract,
        same rationale as IRecallScheduleRepository.update. Identity fields
        and created_at are never written; updated_at bumps in the database.
        Raises RecallCalendarEventNotFoundError for an unknown id."""

    @abstractmethod
    async def delete_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> None: ...

    @abstractmethod
    async def list_by_user_id(self, user_id: uuid.UUID) -> list[RecallCalendarEventRecord]: ...

    @abstractmethod
    async def delete_by_user_id(self, user_id: uuid.UUID) -> None:
        """Bulk version of delete_by_user_and_topic - every recall calendar
        event mapping this user has, across all topics."""
