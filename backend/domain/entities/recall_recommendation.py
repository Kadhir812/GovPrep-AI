from dataclasses import dataclass
from datetime import date

from domain.entities.forgetting_trend import ForgettingTrend


@dataclass(frozen=True, slots=True)
class RecallRecommendation:
    """RecallService's output: the recommended next revision date, plus the
    intermediate values it was computed from (interval length and the
    forgetting-trend analysis) so a caller can display or persist the
    reasoning without recomputing it - the same pair-the-result-with-its-
    derivation shape as SavedStudyPlan{plan, schedule}."""

    next_revision_date: date
    interval_days: int
    forgetting_trend: ForgettingTrend
