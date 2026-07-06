import uuid
from abc import ABC, abstractmethod

from domain.entities.revision_record import RevisionRecord


class IRevisionHistoryRepository(ABC):
    @abstractmethod
    async def list_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> list[RevisionRecord]: ...

    @abstractmethod
    async def create(
        self, user_id: uuid.UUID, topic_id: str, accuracy: float, confidence: float | None = None
    ) -> RevisionRecord:
        """Append one completed revision. revised_at is set by the database
        (server default now()) - revisions are recorded as they happen, not
        backdated."""

    @abstractmethod
    async def delete_by_user(self, user_id: uuid.UUID) -> None: ...
