import uuid
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class EvaluationResult:
    attempt_id: uuid.UUID
    score: int
    correct: int
    wrong: int
    percentage: float
