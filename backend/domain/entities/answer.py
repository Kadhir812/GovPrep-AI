import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Answer:
    id: uuid.UUID
    test_attempt_id: uuid.UUID
    question_id: uuid.UUID
    answer_text: str
    is_correct: bool | None
    answered_at: datetime
