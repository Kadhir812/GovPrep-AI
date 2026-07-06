from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class StudyPlanInput:
    exam_date: date
    daily_hours: float
    subjects: tuple[str, ...]
