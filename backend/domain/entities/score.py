import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class Score:
    id: uuid.UUID
    test_attempt_id: uuid.UUID
    total_questions: int
    correct_answers: int
    score_percent: float
    graded_at: datetime
