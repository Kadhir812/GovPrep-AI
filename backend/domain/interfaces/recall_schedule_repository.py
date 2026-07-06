import uuid
from abc import ABC, abstractmethod
from datetime import date, datetime

from domain.entities.recall_schedule_record import RecallScheduleRecord


class IRecallScheduleRepository(ABC):
    @abstractmethod
    async def get_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> RecallScheduleRecord | None: ...

    @abstractmethod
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
    ) -> RecallScheduleRecord: ...

    @abstractmethod
    async def update(self, schedule: RecallScheduleRecord) -> RecallScheduleRecord:
        """Write the schedule's mutable state back by id: last_studied,
        last_revision, next_revision, accuracy, confidence, missed_count,
        difficulty, status. Identity fields (id, user_id, topic_id) and
        created_at are never written; updated_at is bumped by the database.
        Takes the whole record rather than a per-field argument list so a
        caller updates by loading, dataclasses.replace()-ing what changed,
        and passing the result - no way to zip values against the wrong
        columns. Raises RecallScheduleNotFoundError for an unknown id."""

    @abstractmethod
    async def delete_by_user(self, user_id: uuid.UUID) -> None: ...
