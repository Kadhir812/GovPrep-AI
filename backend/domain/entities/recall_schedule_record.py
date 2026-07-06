import uuid
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True, slots=True)
class RecallScheduleRecord:
    """Current spaced-repetition state for one (user, topic) - the domain
    shape of a `recall_schedule` row (see recall-database.md)."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str
    last_studied: datetime
    last_revision: datetime | None
    next_revision: date
    accuracy: float | None
    confidence: float | None
    missed_count: int
    difficulty: str | None
    status: str
    created_at: datetime
    updated_at: datetime
