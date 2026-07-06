import uuid
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class StudentAnswer:
    question_id: uuid.UUID
    answer_text: str
