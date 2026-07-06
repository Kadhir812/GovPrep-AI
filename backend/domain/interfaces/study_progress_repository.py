import uuid
from abc import ABC, abstractmethod
from datetime import datetime

from domain.entities.study_progress_record import StudyProgressRecord


class IStudyProgressRepository(ABC):
    @abstractmethod
    async def get_by_user(self, user_id: uuid.UUID) -> StudyProgressRecord | None: ...

    @abstractmethod
    async def create(
        self,
        user_id: uuid.UUID,
        study_hours: float = 0.0,
        completion: float = 0.0,
        average_score: float | None = None,
        last_studied: datetime | None = None,
    ) -> StudyProgressRecord: ...

    @abstractmethod
    async def update(self, progress: StudyProgressRecord) -> StudyProgressRecord:
        """Write the roll-up's mutable state back by id (study_hours,
        completion, average_score, last_studied). Identity fields and
        created_at are never written; updated_at bumps in the database.
        Whole-record argument for the same reason as
        IRecallScheduleRepository.update. Raises StudyProgressNotFoundError
        for an unknown id."""

    @abstractmethod
    async def delete_by_user(self, user_id: uuid.UUID) -> None: ...
