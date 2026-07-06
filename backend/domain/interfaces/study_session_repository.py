import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from domain.entities.study_session_record import StudySessionRecord


class IStudySessionRepository(ABC):
    @abstractmethod
    async def create(
        self,
        user_id: uuid.UUID,
        topic_id: str,
        studied_at: datetime | None = None,
        study_hours: float | None = None,
    ) -> StudySessionRecord: ...

    @abstractmethod
    async def list_by_user_and_topic(self, user_id: uuid.UUID, topic_id: str) -> list[StudySessionRecord]: ...

    @abstractmethod
    async def delete_by_user(self, user_id: uuid.UUID) -> None: ...
