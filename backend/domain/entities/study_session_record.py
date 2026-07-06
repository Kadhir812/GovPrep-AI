import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class StudySessionRecord:
    """One persisted study event - the domain shape of a `study_sessions`
    row (see recall-database.md), same persisted-record role as
    RevisionRecord."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str
    studied_at: datetime
    study_hours: float | None
    created_at: datetime
