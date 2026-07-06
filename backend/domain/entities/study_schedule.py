from dataclasses import dataclass
from datetime import date

DAY_TYPE_STUDY = "study"
DAY_TYPE_REVISION = "revision"
DAY_TYPE_MOCK_TEST = "mock_test"


@dataclass(frozen=True, slots=True)
class PlannedDay:
    plan_date: date
    day_type: str
    subject: str | None
    hours: float


@dataclass(frozen=True, slots=True)
class WeeklyMilestone:
    week_number: int
    week_start: date
    week_end: date
    subjects: tuple[str, ...]
    revision_day: date | None
    mock_test_day: date | None
    total_study_hours: float


@dataclass(frozen=True, slots=True)
class MonthlyMilestone:
    month_start: date
    subjects: tuple[str, ...]
    total_study_hours: float


@dataclass(frozen=True, slots=True)
class GeneratedStudyPlan:
    daily_schedule: tuple[PlannedDay, ...]
    weekly_milestones: tuple[WeeklyMilestone, ...]
    monthly_milestones: tuple[MonthlyMilestone, ...]
