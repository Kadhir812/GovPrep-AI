from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class DifficultyBreakdown:
    difficulty: str
    total: int
    correct: int
    accuracy: float
