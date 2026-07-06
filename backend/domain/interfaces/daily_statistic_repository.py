import uuid
from abc import ABC, abstractmethod
from datetime import date

from domain.entities.daily_statistic_record import DailyStatisticRecord


class IDailyStatisticRepository(ABC):
    @abstractmethod
    async def get_by_user_and_date(self, user_id: uuid.UUID, stat_date: date) -> DailyStatisticRecord | None: ...

    @abstractmethod
    async def list_by_user(
        self, user_id: uuid.UUID, start_date: date | None = None, end_date: date | None = None
    ) -> list[DailyStatisticRecord]:
        """Days for one user, oldest first, optionally bounded (inclusive on
        both ends) - the range read the stat_date index anticipates. Plain
        row retrieval only: no SUM/AVG aggregation lives here (no
        analytics), that is a future Progress service's job."""

    @abstractmethod
    async def create(
        self,
        user_id: uuid.UUID,
        stat_date: date,
        study_hours: float = 0.0,
        average_score: float | None = None,
    ) -> DailyStatisticRecord: ...

    @abstractmethod
    async def update(self, statistic: DailyStatisticRecord) -> DailyStatisticRecord:
        """Same whole-record contract as IStudyProgressRepository.update.
        Raises DailyStatisticNotFoundError for an unknown id."""

    @abstractmethod
    async def delete_by_user(self, user_id: uuid.UUID) -> None: ...
