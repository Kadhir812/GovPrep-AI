# Recall Agent — Interval Algorithm

Custom spaced-repetition interval calculation: turns the latest revision's signals into the next
revision date. Pure Python arithmetic — no LLM, no database access, no randomness — and
deliberately **neither SM-2 nor FSRS**: there is no ease-factor recurrence updated per review, no
0–5 quality grades, and no stability/retrievability memory model. Every signal is one named,
independently-tunable factor, so any produced interval is explainable by inspection.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/recall_interval.py` | `RecallInterval` — `interval_days`, `next_revision_date` |
| Calculator | `backend/agents/recall/scheduling/recall_interval_calculator.py` | `RecallIntervalCalculator` — the algorithm |

No domain interface, same reasoning as `PlanInputValidator` and `StudyPlanGenerator`
([planner-agent.md](planner-agent.md)): a deterministic rule set injected as a concrete class,
not a swappable-strategy seam nothing needs yet.

## Usage

```python
from agents.recall.scheduling.recall_interval_calculator import RecallIntervalCalculator

calculator = RecallIntervalCalculator()
result = calculator.calculate(
    accuracy=0.8,                  # [0, 1] - from the revision just completed
    confidence=0.6,                # [0, 1] or None (never self-reported)
    difficulty="medium",           # easy / medium / hard; None or unknown -> neutral
    days_since_last_revision=7,    # the gap the accuracy actually measured
    missed_revision_count=0,       # consecutive scheduled revisions not done
)
result.interval_days         # int, always within [1, 90]
result.next_revision_date    # date - reference_date (default today) + interval
```

## The formula

```
anchor   = max(1, days_since_last_revision)
interval = anchor x accuracy_factor x confidence_modifier x difficulty_modifier x miss_penalty
clamped to [1, 90] days;  next_revision_date = reference_date + interval
```

| Factor | Mapping | Range |
|---|---|---|
| `accuracy_factor` | linear: `0.5 + 2.0 x accuracy` — accuracy 1.0 → x2.5, 0.25 → break-even, 0.0 → halve | 0.5 – 2.5 |
| `confidence_modifier` | linear around neutral 0.5: `1.0 ± 0.2` at the extremes; `None` → exactly 1.0 | 0.8 – 1.2 |
| `difficulty_modifier` | `easy` 1.2, `medium` 1.0, `hard` 0.8; unknown label → 1.0 (vocabulary is unconstrained at the schema level, so an unrecognized string must not break scheduling) | 0.8 – 1.2 |
| `miss_penalty` | `0.75^missed_count`, floored at 0.25 — a chronically-missed topic comes back soon rather than asymptotically never | 0.25 – 1.0 |

All constants are named module-level values, so tuning any single behavior is a one-line change.

## Design decisions

- **Anchoring on `days_since_last_revision` is what makes intervals grow** across successive
  successful revisions *without the calculator holding any per-topic state*: the previous gap is
  read back from `recall_schedule` (see [recall-database.md](recall-database.md)), survives
  restarts, and is precisely the gap the latest `accuracy` measured. Verified: six consecutive
  good revisions (accuracy 0.9, confidence 0.8) expand the gap 3 → 8 → 21 → 54 → 90 → 90 days.
- **Confidence swings less than accuracy** (±20% vs. x0.5–x2.5) because it's a self-report, not
  a measurement — it nudges, never dominates.
- **`None` inputs are neutral, not errors**: `confidence`/`difficulty` are nullable in
  `recall_schedule`, and the absence of a signal must not move the interval either way.
- **Bounds are honest floors/ceilings**: minimum 1 day (never "revise today or earlier"),
  maximum 90 days (a mastered topic still resurfaces within an exam-preparation horizon).
- **Out-of-range inputs raise `ValueError`** (`accuracy`/`confidence` outside [0, 1], negative
  day/miss counts) — same malformed-vs-policy line the Pydantic schemas draw
  ([recall-database.md](recall-database.md#pydantic-schemas)).

## Verified behavior

Exercised directly across seven checks: each adaptation direction is monotonic with all else
fixed (accuracy 0→1 yields 4/7/10/14/18 days on a 7-day gap; confidence 0→1 yields 11–16;
misses 0→6 shrink 13→3; hard 11 < medium 13 < easy 16); six successful revisions expand the gap
to the cap; low accuracy (0.1) shrinks a 30-day gap; 50 misses floor out at the minimum rather
than vanishing; extreme inputs clamp to exactly 1 and 90; `None` confidence equals 0.5 and
`None`/unknown/`" Medium "` difficulty all equal `medium`; `next_revision_date` is exactly
`reference_date + interval_days` and repeated calls are identical; all five out-of-range inputs
raise `ValueError`.

## Known gaps / next steps

- Now called from `RecallService` (see [recall-service.md](recall-service.md)), which feeds it
  the recency-weighted retention (`1 − forgetting_score`) as `accuracy` and the schedule row's
  `missed_count`/`difficulty`. The write-back side is still missing: nothing persists the
  computed date into `recall_schedule.next_revision` or increments `missed_count`.
- Constants (growth range, swings, penalty, 90-day cap) are reasoned defaults, not tuned against
  real revision data.
- `difficulty` arrives as a per-topic label; nothing yet derives it from observed performance
  (e.g. persistently low accuracy could reclassify a topic as `hard`).
