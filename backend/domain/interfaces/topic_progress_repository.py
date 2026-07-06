import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from domain.entities.topic_progress_record import TopicProgressRecord


class ITopicProgressRepository(ABC):
    @abstractmethod
    async def get_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> TopicProgressRecord | None: ...

    @abstractmethod
    async def list_by_user(self, user_id: uuid.UUID) -> list[TopicProgressRecord]: ...

    @abstractmethod
    async def create(
        self,
        user_id: uuid.UUID,
        topic_id: str,
        study_hours: float = 0.0,
        completion: float = 0.0,
        average_score: float | None = None,
        last_studied: datetime | None = None,
    ) -> TopicProgressRecord: ...

    @abstractmethod
    async def update(self, progress: TopicProgressRecord) -> TopicProgressRecord:
        """Same whole-record contract as IStudyProgressRepository.update.
        Raises TopicProgressNotFoundError for an unknown id."""

    @abstractmethod
    async def delete_by_user(self, user_id: uuid.UUID) -> None: ...
