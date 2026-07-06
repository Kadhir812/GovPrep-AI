from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class RecallInterval:
    """Result of one recall-interval calculation: the interval itself and
    the next_revision_date it implies (reference date + interval). Both are
    carried so a caller persisting recall_schedule.next_revision doesn't
    re-derive the date, and one showing "come back in N days" doesn't
    re-derive the interval."""

    interval_days: int
    next_revision_date: date
