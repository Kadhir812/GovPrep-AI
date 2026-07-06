import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class TopicProgressRecord:
    """Per-topic progress - the domain shape of a `topic_progress` row (one
    per (user, topic), see progress-database.md)."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str
    study_hours: float
    completion: float
    average_score: float | None
    last_studied: datetime | None
    created_at: datetime
    updated_at: datetime
