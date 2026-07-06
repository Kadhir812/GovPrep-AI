from dataclasses import dataclass

from domain.entities.difficulty_breakdown import DifficultyBreakdown


@dataclass(frozen=True, slots=True)
class AnalyticsResult:
    score: int
    accuracy: float
    weak_topics: tuple[str, ...]
    strong_topics: tuple[str, ...]
    difficulty_breakdown: tuple[DifficultyBreakdown, ...]
