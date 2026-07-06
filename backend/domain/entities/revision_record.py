import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class RevisionRecord:
    """One persisted revision event - the domain shape of a
    `revision_history` row (see recall-database.md), the same
    persisted-record role ChunkRecord plays for chunks. Produced by a future
    recall repository; consumed today by the forgetting trend service."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str
    revised_at: datetime
    accuracy: float
    confidence: float | None
    created_at: datetime
