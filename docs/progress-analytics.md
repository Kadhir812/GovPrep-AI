# Progress Service — Analytics

Read-only analytics snapshot of one user's progress: overall completion, per-subject completion,
average score, strong/weak topics, and total study hours, returned as one plain analytics object.
Computed entirely from the current-state roll-up tables
([progress-database.md](progress-database.md)) that `StudyTrackingService` maintains — never by
scanning the `study_sessions` event log, which is exactly what those roll-ups exist to avoid.
**No database writes** (no unit of work, no repository write methods in the dependency graph —
the same read-only posture as `RecallService`), **no charts, and no API/frontend**, per scope.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Result entity | `backend/domain/entities/progress_analytics.py` | `ProgressAnalytics`, `SubjectCompletion` |
| Service | `backend/services/progress/progress_analytics_service.py` | `ProgressAnalyticsService.get_analytics(user_id)` |

No new repository methods were needed — `IStudyProgressRepository.get_by_user` and
`ITopicProgressRepository.list_by_user` already existed.

## Usage

```python
service = ProgressAnalyticsService(
    study_progress_repository=SqlAlchemyStudyProgressRepository(session),
    topic_progress_repository=SqlAlchemyTopicProgressRepository(session),
)
analytics = await service.get_analytics(user_id)

analytics.overall_completion   # float [0, 1] - from the study_progress roll-up
analytics.subject_completion   # tuple[SubjectCompletion, ...] - per topic: subject, completion, study_hours
analytics.average_score        # float [0, 1] | None - mean over scored topics
analytics.strong_topics        # tuple[str, ...] - topic average_score >= 0.8
analytics.weak_topics          # tuple[str, ...] - topic average_score < 0.5
analytics.study_hours          # float - from the study_progress roll-up
```

## Field sources

| Field | Source |
|---|---|
| `overall_completion`, `study_hours` | The user's `study_progress` row; `0.0` for a user with no study events yet — truthful zeros (zero hours studied is a fact, unlike a fabricated score) |
| `subject_completion` | One entry per `topic_progress` row, in the repository's topic order. "Subject" carries the same opaque topic-label vocabulary as `topic_id` everywhere else — the schema has no separate subject taxonomy ([progress-database.md](progress-database.md#design-decisions)), so the chapter/section label is the only subject dimension that exists |
| `average_score` | Unweighted mean of `topic_progress.average_score` across topics that have one; `None` when no tracked topic has a score (the NULL-over-fabricated-zero policy) |
| `strong_topics` / `weak_topics` | Threshold on each scored topic's `average_score` — same weak/strong semantics as the Test Agent's per-attempt analytics ([test-agent.md](test-agent.md#analytics): 50% / 80%), expressed on the progress tables' `[0, 1]` fraction scale. The band in between lands in **neither** list, and an unscored topic lands in neither list (it still appears in `subject_completion`) |

## Design decisions

- **Roll-ups only, no cross-agent re-aggregation** — `average_score` reads what the progress
  tables know rather than reaching around them to re-aggregate the Test Agent's
  `scores`/`answers` or the recall `revision_history`. Nothing populates
  `topic_progress.average_score` yet (score tracking is its own future stage, see
  [study-tracking-service.md](study-tracking-service.md#known-gaps--next-steps)), so today this
  reports `None` — truthfully. When the score-tracking stage lands, this service needs zero
  changes.
- **Thresholds are named constants** (`WEAK_TOPIC_THRESHOLD = 0.5`,
  `STRONG_TOPIC_THRESHOLD = 0.8`) in the service module, one-line tunable, mirroring
  `agents/testmc/analytics/analytics_service.py`.
- **An untracked user gets an empty snapshot, not an error** — rows are created lazily by
  `StudyTrackingService`, so "no rows" just means "hasn't studied yet"; unlike
  `InsufficientRecallHistoryError` (where an interval would be fabricated adaptation), zeros and
  empty tuples here are the literal truth.
- **No new interface for the service** — like `StudyResponseFormatter` and
  `AnalyticsService` (Test Agent), this is deterministic glue over repository interfaces, not a
  swappable algorithm.

## Verified behavior

Unit-level with fake repositories: an untracked user returned zeros/`None`/empty tuples; tracked
but unscored topics returned pass-through roll-up values with `average_score=None` and both
topic lists empty; a six-topic mix verified both boundaries (0.8 → strong, 0.5 → neither,
0.3 → weak, unscored → neither list but still in `subject_completion`, average over exactly the
five scored topics); the fakes' write methods raise on call, proving the service never writes;
and `ProgressAnalytics` is immutable.

End-to-end against the **live Postgres container**: a seeded user ran two real
`StudyTrackingService.record_study` events (one completing its chapter), per-topic scores were
set via `ITopicProgressRepository.update` to simulate the future score-tracking stage, and
`get_analytics` returned exactly `overall_completion=0.5`, `study_hours=4.5`, both subjects (in
the repository's topic order), `average_score=0.6`, strong `("8.1 Liberalism",)`, weak
`("2.2 Essential Elements of State",)` — with `topic_progress` row counts and `updated_at`
byte-identical before and after the call (confirming zero writes), and cascade cleanup removing
every progress row.

## Known gaps / next steps

- `topic_progress.average_score` now has a manual writer — `PATCH /api/v1/progress/score`
  (see [progress-api.md](progress-api.md)) — so the score-derived fields populate when clients
  report scores. Now also has two automatic writers: `TestProgressSyncService`
  (see [test-progress-integration.md](test-progress-integration.md)), called by the Test Graph's
  `progress_update` node, sets `average_score` from a test attempt's percentage (converted to
  this table's `[0, 1]` scale); and `RecallProgressSyncService`
  (see [recall-progress-integration.md](recall-progress-integration.md)), called by the Recall
  Graph's `progress_update` node, sets it from the recall schedule's rolling accuracy (already
  `[0, 1]`, no conversion needed). Not a rolling average yet: each writer overwrites the value
  rather than blending it with prior scores or with each other's — if both run for the same
  topic, whichever ran most recently wins.
- Now composed by `ProgressPipeline` (see [progress-pipeline.md](progress-pipeline.md)) and
  wired into the API at `GET /api/v1/progress/analytics`
  (see [progress-api.md](progress-api.md)).
- Subject granularity **is** topic granularity — a real subject taxonomy (e.g. grouping
  `"8.1 Liberalism"` under "Political Science") would need schema the codebase doesn't have.
- The average is per-topic-unweighted — a topic with one scored event counts the same as one
  with fifty; weighting needs per-topic score counts the schema doesn't carry.
- `daily_statistics` is untouched here (still has no writer or reader beyond its repository).
