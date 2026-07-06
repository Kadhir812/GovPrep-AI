from collections.abc import Sequence

from domain.entities.forgetting_trend import (
    TREND_DECLINING,
    TREND_IMPROVING,
    TREND_STABLE,
    ForgettingTrend,
)
from domain.entities.revision_record import RevisionRecord

# Recency weighting for the forgetting score: the most recent revision has
# weight 1.0, the one before 0.5, then 0.25, ... - the latest two sessions
# carry ~80% of the score. What the user recalls *now* is what forgetting
# means, so old sessions fade out of the score the same way the memories
# they measured did.
RECENCY_DECAY = 0.5

# Trend classification: the least-squares slope of accuracy per revision
# step. Within +/-0.05 accuracy-per-revision counts as stable - small
# wobbles between sessions are measurement noise, not a direction.
TREND_SLOPE_THRESHOLD = 0.05


class ForgettingTrendService:
    """Analyzes one topic's revision history into a forgetting score and a
    performance trend. Pure arithmetic over already-persisted
    RevisionRecords - no LLM, no database access, no randomness, and no
    scheduling: nothing here computes an interval or a next_revision date
    (that is RecallIntervalCalculator's job, see
    agents/recall/scheduling/); this service only says how well the topic
    is being retained and which way that is heading.

    - forgetting_score = 1 - recency-weighted mean accuracy, in [0, 1].
      Recent revisions dominate (RECENCY_DECAY), so one bad session long
      ago doesn't haunt a topic the user has since mastered - and vice
      versa.
    - trend = sign of the least-squares slope of accuracy over revision
      *sequence* (1st, 2nd, 3rd, ...), not calendar time: revisions are
      irregularly spaced by design (that's what spaced repetition does), and
      a long gap before a revision shouldn't make that revision count as
      more or less of a direction change than it was.

    A single revision has no basis for a direction, so it classifies as
    stable - reporting only what's knowable, same policy as
    progress_percent (knowledge-base-api.md). An empty history raises
    ValueError: no revisions means there is nothing to measure, and a
    fabricated neutral score would be indistinguishable from a real one."""

    def analyze(self, revision_history: Sequence[RevisionRecord]) -> ForgettingTrend:
        if not revision_history:
            raise ValueError("revision_history must contain at least one revision")

        ordered = sorted(revision_history, key=lambda record: record.revised_at)
        accuracies = [record.accuracy for record in ordered]

        return ForgettingTrend(
            forgetting_score=self._forgetting_score(accuracies),
            trend=self._classify_trend(accuracies),
        )

    @staticmethod
    def _forgetting_score(accuracies: list[float]) -> float:
        total_weight = 0.0
        weighted_accuracy = 0.0
        for age, accuracy in enumerate(reversed(accuracies)):  # age 0 = most recent
            weight = RECENCY_DECAY**age
            total_weight += weight
            weighted_accuracy += weight * accuracy

        score = 1.0 - weighted_accuracy / total_weight
        return min(1.0, max(0.0, score))

    @staticmethod
    def _classify_trend(accuracies: list[float]) -> str:
        n = len(accuracies)
        if n < 2:
            return TREND_STABLE

        # Least-squares slope of accuracy against revision index 0..n-1.
        mean_index = (n - 1) / 2
        mean_accuracy = sum(accuracies) / n
        covariance = sum((i - mean_index) * (a - mean_accuracy) for i, a in enumerate(accuracies))
        variance = sum((i - mean_index) ** 2 for i in range(n))
        slope = covariance / variance

        if slope > TREND_SLOPE_THRESHOLD:
            return TREND_IMPROVING
        if slope < -TREND_SLOPE_THRESHOLD:
            return TREND_DECLINING
        return TREND_STABLE
