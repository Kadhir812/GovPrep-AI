from dataclasses import dataclass

TREND_IMPROVING = "improving"
TREND_STABLE = "stable"
TREND_DECLINING = "declining"


@dataclass(frozen=True, slots=True)
class ForgettingTrend:
    """Result of analyzing one topic's revision history:
    `forgetting_score` in [0, 1] - 0.0 means recent revisions recall
    everything, 1.0 means they recall nothing - and `trend`, one of the
    TREND_* constants describing where performance is heading."""

    forgetting_score: float
    trend: str
