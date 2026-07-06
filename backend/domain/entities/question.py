import uuid
from dataclasses import dataclass
from datetime import datetime

QUESTION_TYPE_MCQ = "mcq"


@dataclass(frozen=True, slots=True)
class Question:
    id: uuid.UUID
    test_id: uuid.UUID
    question_text: str
    question_type: str
    options: tuple[str, ...] | None
    correct_answer: str
    order_index: int
    topic: str | None
    difficulty: str | None
    created_at: datetime
