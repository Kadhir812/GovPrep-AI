# Recall Agent — Forgetting Trend Service

Analyzes one topic's revision history into a **forgetting score** and a performance **trend**
(`improving` / `stable` / `declining`). Pure arithmetic over already-persisted revision records —
no LLM, no database access, no randomness, and **no scheduling**: nothing here computes an
interval or a `next_revision` date (that is [recall-algorithm.md](recall-algorithm.md)'s job);
this service only says how well a topic is being retained and which way that is heading.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entities | `backend/domain/entities/{revision_record,forgetting_trend}.py` | `RevisionRecord` (domain shape of a `revision_history` row), `ForgettingTrend` (`forgetting_score`, `trend`) + `TREND_*` constants |
| Service | `backend/agents/recall/trend/forgetting_trend_service.py` | `ForgettingTrendService.analyze(revision_history) -> ForgettingTrend` |

`RevisionRecord` is the persisted-record entity for `revision_history`
([recall-database.md](recall-database.md)) — the same role `ChunkRecord` plays for chunks — and
is what a future recall repository will return; this service consumes it without knowing where
it came from.

## Usage

```python
from agents.recall.trend.forgetting_trend_service import ForgettingTrendService

service = ForgettingTrendService()
result = service.analyze(revision_records)   # any order; sorted by revised_at internally

result.forgetting_score  # float in [0, 1]: 0.0 = recalls everything, 1.0 = recalls nothing
result.trend             # "improving" | "stable" | "declining"
```

## How it works

- **Forgetting score = 1 − recency-weighted mean accuracy.** Weights decay by `0.5` per step
  into the past (most recent revision weight 1.0, previous 0.5, then 0.25, ...), so the latest
  two sessions carry ~80% of the score. What the user recalls *now* is what forgetting means: a
  bad session long ago doesn't haunt a topic the user has since mastered — verified, a
  `0.1, 0.9, 0.95, 1.0` history scores just `0.087` — and, symmetrically, early mastery doesn't
  mask current decline.
- **Trend = sign of the least-squares slope of accuracy over revision sequence** (1st, 2nd,
  3rd, ...), not calendar time: revisions are irregularly spaced *by design* (that's what spaced
  repetition does), so a long gap before a revision shouldn't make that revision count as more
  or less of a direction change than it was. A slope within `±0.05` accuracy-per-revision
  classifies as `stable` — small wobbles between sessions are measurement noise, not a
  direction.

## Edge-case policy

| Situation | Result | Why |
|---|---|---|
| Single revision | `stable`, score `= 1 − accuracy` | No basis for a direction — reporting only what's knowable, same policy as `progress_percent` ([knowledge-base-api.md](knowledge-base-api.md#processing-progress)) |
| Empty history | `ValueError` | Nothing to measure; a fabricated neutral score would be indistinguishable from a real one |
| Unsorted input | Identical result | Sorted by `revised_at` internally — callers shouldn't have to know the ordering contract |

## Verified behavior

Exercised directly across eight checks: rising accuracies (`0.3→0.9`) classify `improving`,
falling ones `declining`, small wobbles (`0.7, 0.72, 0.69, 0.71`) `stable`; the same four
accuracies in opposite orders produce very different scores (0.247 improving vs 0.553
declining), proving recency weighting; all-perfect history scores exactly `0.0` and all-zero
exactly `1.0`; shuffled input matches sorted input; a single revision is `stable` with score
`1 − accuracy`; an early `0.1` before three near-perfect sessions scores `0.087`; empty history
raises `ValueError`; repeated calls are identical.

## Known gaps / next steps

- Now called from `RecallService` (see [recall-service.md](recall-service.md)), which uses
  `1 − forgetting_score` as the interval algorithm's `accuracy` input and returns the trend on
  its `RecallRecommendation`. Acting on the trend beyond that (surfacing declining topics,
  `difficulty` reclassification) is still open.
- `RECENCY_DECAY` (0.5) and `TREND_SLOPE_THRESHOLD` (±0.05) are reasoned defaults, not tuned
  against real revision data.
- `confidence` is carried on `RevisionRecord` but unused here — the score is built on measured
  accuracy only; whether self-reported confidence should shade a *forgetting* measure is an open
  product question.
- Trend is a single label over the whole history; a windowed variant (e.g. trend over the last N
  revisions only) may become necessary once histories grow long.
