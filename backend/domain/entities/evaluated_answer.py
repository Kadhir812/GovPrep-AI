import uuid
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EvaluatedAnswer:
    question_id: uuid.UUID
    answer_text: str
    is_correct: bool
