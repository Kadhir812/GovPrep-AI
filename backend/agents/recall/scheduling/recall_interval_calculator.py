from datetime import date, timedelta

from domain.entities.recall_interval import RecallInterval

# Interval bounds (days). The floor guarantees a revision is never scheduled
# for "today or earlier"; the ceiling keeps a long-mastered topic from
# drifting out of an exam-preparation horizon entirely.
MIN_INTERVAL_DAYS = 1
MAX_INTERVAL_DAYS = 90

# Accuracy maps linearly onto a growth factor applied to the previous gap:
# accuracy 1.0 -> x2.5 (recalled everything: wait much longer),
# accuracy 0.25 -> x1.0 (break-even), accuracy 0.0 -> x0.5 (halve the gap).
ACCURACY_FACTOR_MIN = 0.5
ACCURACY_FACTOR_MAX = 2.5

# Confidence nudges the interval by at most +/-20% around neutral 0.5 -
# a self-report, so it's deliberately a weaker signal than measured accuracy.
CONFIDENCE_SWING = 0.2

# Per-topic difficulty modifier. Unknown/None vocabulary values fall back to
# neutral 1.0 - difficulty strings are unconstrained at the schema level
# (see recall-database.md), so an unrecognized label must not break
# scheduling.
DIFFICULTY_MODIFIERS = {"easy": 1.2, "medium": 1.0, "hard": 0.8}
DIFFICULTY_NEUTRAL = 1.0

# Every missed revision shrinks the interval by a quarter, compounding, but
# never below the floor factor - a chronically-missed topic should come back
# soon, not asymptotically approach never-scheduled.
MISS_PENALTY = 0.75
MISS_PENALTY_FLOOR = 0.25


class RecallIntervalCalculator:
    """Custom spaced-repetition interval algorithm: pure arithmetic over the
    latest revision's signals - no LLM, no database access, no randomness,
    and deliberately neither SM-2 (no ease-factor recurrence, no 0-5 quality
    grades) nor FSRS (no stability/retrievability memory model). Every
    signal is one named, independently-tunable factor, so the resulting
    interval is explainable by inspection:

        anchor   = max(1, days_since_last_revision)      # the gap that was just tested
        interval = anchor x accuracy_factor x confidence_modifier
                          x difficulty_modifier x miss_penalty
        clamped to [MIN_INTERVAL_DAYS, MAX_INTERVAL_DAYS]

    Adaptation rules, as specified:
      - high accuracy -> longer interval, low accuracy -> shorter
      - high confidence -> longer, low confidence -> shorter (weaker swing)
      - harder topics -> shorter, easier -> longer
      - every missed revision -> shorter (compounding, floored)

    Anchoring the growth on days_since_last_revision is what makes intervals
    expand over successive successful revisions without this class holding
    any per-topic state: the previous gap is read back from recall_schedule
    (last_revision/next_revision), survives restarts, and is the gap the
    latest accuracy actually measured."""

    def calculate(
        self,
        accuracy: float,
        confidence: float | None,
        difficulty: str | None,
        days_since_last_revision: int,
        missed_revision_count: int,
        reference_date: date | None = None,
    ) -> RecallInterval:
        if not 0.0 <= accuracy <= 1.0:
            raise ValueError(f"accuracy must be within [0, 1], got {accuracy}")
        if confidence is not None and not 0.0 <= confidence <= 1.0:
            raise ValueError(f"confidence must be within [0, 1], got {confidence}")
        if days_since_last_revision < 0:
            raise ValueError(f"days_since_last_revision must be >= 0, got {days_since_last_revision}")
        if missed_revision_count < 0:
            raise ValueError(f"missed_revision_count must be >= 0, got {missed_revision_count}")

        anchor = max(1, days_since_last_revision)

        accuracy_factor = ACCURACY_FACTOR_MIN + (ACCURACY_FACTOR_MAX - ACCURACY_FACTOR_MIN) * accuracy
        confidence_modifier = self._confidence_modifier(confidence)
        difficulty_modifier = DIFFICULTY_MODIFIERS.get(
            difficulty.strip().lower() if difficulty else "", DIFFICULTY_NEUTRAL
        )
        miss_penalty = max(MISS_PENALTY_FLOOR, MISS_PENALTY**missed_revision_count)

        raw_interval = anchor * accuracy_factor * confidence_modifier * difficulty_modifier * miss_penalty
        interval_days = min(MAX_INTERVAL_DAYS, max(MIN_INTERVAL_DAYS, round(raw_interval)))

        start = reference_date if reference_date is not None else date.today()
        return RecallInterval(
            interval_days=interval_days,
            next_revision_date=start + timedelta(days=interval_days),
        )

    @staticmethod
    def _confidence_modifier(confidence: float | None) -> float:
        # None (never self-reported, nullable in recall_schedule) is neutral:
        # absence of a signal must not move the interval either way.
        if confidence is None:
            return 1.0
        return 1.0 + CONFIDENCE_SWING * (confidence - 0.5) * 2
