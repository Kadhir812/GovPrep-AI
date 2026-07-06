# Recall Agent — Recall Service

Read-only recall recommendation for one `(user, topic)`: loads study history, revision outcomes,
and confidence from the recall tables, runs the forgetting-trend analysis and the interval
algorithm, and returns the next revision date. **No database update** — no unit of work and no
repository write methods anywhere in its dependency graph; persisting the recommendation back
into `recall_schedule` is a deliberately separate, not-yet-built write stage.

## Workflow

```
recommend(user_id, topic_id, reference_date=today)
  -> Load study history      (IStudySessionRepository)
  -> Load revision outcomes  (IRevisionHistoryRepository)     "test scores" + per-revision confidence
  -> Load schedule state     (IRecallScheduleRepository)      missed_count, difficulty, rolling confidence
  -> Forgetting trend        (ForgettingTrendService)          see recall-forgetting-trend.md
  -> Interval algorithm      (RecallIntervalCalculator)        see recall-algorithm.md
  -> RecallRecommendation{next_revision_date, interval_days, forgetting_trend}
```

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entities | `backend/domain/entities/{study_session_record,recall_schedule_record,recall_recommendation}.py` | `StudySessionRecord`, `RecallScheduleRecord`, `RecallRecommendation` |
| Domain interfaces | `backend/domain/interfaces/{study_session,revision_history,recall_schedule}_repository.py` | `IStudySessionRepository`, `IRevisionHistoryRepository`, `IRecallScheduleRepository` — read methods only |
| Repositories | `backend/repositories/postgres/{study_session,revision_history,recall_schedule}_repository.py` | `SqlAlchemy*Repository` implementations |
| Exception | `backend/core/exceptions/recall.py` | `InsufficientRecallHistoryError` |
| Service | `backend/agents/recall/recall_service.py` | `RecallService` — the workflow above |

This service uses only the read methods (`list_by_user_and_topic`, `get_by_user_and_topic`);
`IRecallScheduleRepository` also carries `create`/`update` for the future write stage (see
[recall-database.md](recall-database.md#repositories)) — `RecallService` deliberately never
calls them. The two algorithms are injected as concrete classes, like
`StudyPlanGenerator` in `PlannerService`: deterministic rule sets, not swappable-strategy seams.

## How loaded data maps onto the algorithm's inputs

| Calculator input | Source |
|---|---|
| `accuracy` | `1 − forgetting_score` — the recency-weighted retention across the **whole** history, not just the last revision's score; this is where "use historical performance" happens |
| `confidence` | The most recent revision's self-report → falls back to the schedule row's rolling value → else `None` (neutral) |
| `difficulty` | Schedule row (`None` → neutral if no row) |
| `missed_revision_count` | Schedule row (`0` if no row — no misses have ever been tracked) |
| `days_since_last_revision` | Days since the most recent **memory event**: the later of the last revision and the last study session — re-studying a topic restarts the gap being tested, so an old revision date alone would overstate how long the memory has gone unrefreshed |

## Edge-case policy

- **No revision rows → `InsufficientRecallHistoryError`**, even if study sessions exist: there
  is no performance to adapt to, and a first-revision scheduling policy is a product decision
  this service deliberately doesn't make — same honesty line as `ForgettingTrendService`'s
  empty-history `ValueError`.
- **No schedule row** is fine: defaults are `missed_count=0`, `difficulty=None` (neutral).
- The returned `RecallRecommendation` pairs the date with the interval and the trend analysis it
  came from — the same result-with-its-derivation shape as `SavedStudyPlan{plan, schedule}`.

## Verified behavior

Unit-level with fake repositories: an improving 3-revision history on a 7-day gap produced a
16-day interval with `next_revision_date = reference + interval`; schedule state (2 misses +
`hard`) shrank it to 7 days; the schedule row's rolling confidence was used when revisions
carried none (low vs high confidence produced shorter vs longer intervals); a study session one
day ago restarted the gap (16 → 2 days); and an empty revision history raised
`InsufficientRecallHistoryError`.

Against the **live Postgres container** with the real repositories: seeded one user with a study
session, two revisions (0.5 → 0.8, latest with confidence 0.7), and a schedule row (1 miss,
`medium`); `recommend()` returned an 11-day interval with trend `improving` and forgetting score
0.300; an unknown topic raised `InsufficientRecallHistoryError`; and row counts plus the
schedule row's `updated_at` were byte-identical before and after — confirming **no database
update**. Test data cascade-deleted afterwards.

## Known gaps / next steps

- The write stage now exists: `RecallPipeline` (see [recall-pipeline.md](recall-pipeline.md))
  runs this service and persists the recommendation into `recall_schedule`. Still missing:
  incrementing `missed_count` when a scheduled date passes unrevised, and recording new
  study/revision rows.
- Not wired into any API route or node — library-level only, the same initial posture as every
  other agent stage.
- "Test scores" are read from `revision_history.accuracy`; nothing yet bridges the Test Agent's
  `scores`/`answers` tables into revision rows, so a graded test doesn't automatically count as
  a revision (attribution across agents is by convention only, see
  [recall-database.md](recall-database.md#known-gaps--next-steps)).
- Single-topic scope: no "recommend across all my topics / what's due today" query yet — that
  needs a `list`-shaped read on `recall_schedule` (e.g. by `next_revision <= today`, which its
  index already anticipates).
