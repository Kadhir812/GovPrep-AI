import uuid
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True, slots=True)
class DailyStatisticRecord:
    """One day's statistics - the domain shape of a `daily_statistics` row
    (one per (user, stat_date), see progress-database.md)."""

    id: uuid.UUID
    user_id: uuid.UUID
    stat_date: date
    study_hours: float
    average_score: float | None
    created_at: datetime
    updated_at: datetime
