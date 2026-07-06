import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class StudyProgressRecord:
    """Overall progress roll-up - the domain shape of a `study_progress` row
    (one per user, see progress-database.md)."""

    id: uuid.UUID
    user_id: uuid.UUID
    study_hours: float
    completion: float
    average_score: float | None
    last_studied: datetime | None
    created_at: datetime
    updated_at: datetime
