import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Test:
    id: uuid.UUID
    title: str
    topic: str | None
    total_questions: int
    created_at: datetime
