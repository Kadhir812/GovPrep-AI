# Progress Service — Study Tracking

Records one study event and rolls it into the progress tables: appends the `study_sessions` row
(the append-only source of truth), then updates the per-topic and overall current-state rows —
study hours, completed chapters, study completion, last studied date — all in one transaction.
The first real writer of the progress tables. **No analytics** (nothing reads trends, averages
scores, or aggregates history beyond the one roll-up it maintains) and **no API**, per scope.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Service | `backend/services/progress/study_tracking_service.py` | `StudyTrackingService.record_study(...)` |
| Result entity | `backend/domain/entities/study_tracking_result.py` | `StudyTrackingResult{session, topic_progress, overall_progress}` |
| New repository method | `IStudySessionRepository.create` / its SqlAlchemy implementation | The `study_sessions` writer (closes that long-standing gap) |

Lives in `services/progress/`, not `agents/` — the architecture spec
(`skills/architecture.md`) defines Progress as a *service*, and like the knowledge-base services
it's plain orchestration over repository interfaces, all constructor-injected.

## Usage

```python
result = await service.record_study(
    user_id=user_id,
    topic_id="8.1 Liberalism",
    study_hours=1.5,
    completed=True,            # this session finished the chapter
    studied_at=None,           # optional backfill; defaults to the DB's now()
)
result.session            # the logged study_sessions row
result.topic_progress     # the chapter's row after the update
result.overall_progress   # the user's roll-up after the update
```

## How each required update happens

| Update | Behavior |
|---|---|
| Study hours | Added to `topic_progress.study_hours` and `study_progress.study_hours`; the session row keeps the raw per-event hours |
| Completed chapters | `completed=True` sets the topic's `completion` to 1.0. Completion is a **ratchet** — re-studying a finished chapter never un-completes it |
| Study completion | `study_progress.completion` = completed topics ÷ topics tracked so far. The denominator is topics the user has *started*, because that's all the schema knows — no syllabus table defines the total chapter count (the documented denominator gap, now given a concrete interim meaning) |
| Last studied date | Taken from the session's own `studied_at` and **never moved backwards** — backfilling an old, forgotten session doesn't make "last studied" lie about the more recent one |

Rows are created lazily: the topic row on first study of that topic, the overall roll-up on the
user's first study event ever. `average_score` and `daily_statistics` are deliberately not
touched — they belong to score-tracking/statistics stages, not study tracking.

All three writes share one `IUnitOfWork` transaction; a failure rolls the session row and both
progress updates back together. Negative hours or a blank topic raise `ValueError` before
anything is written (zero hours is allowed — marking a chapter complete without a measured
duration is a legitimate event).

## Verified behavior

End-to-end against the **live Postgres container** (real repositories +
`SqlAlchemyUnitOfWork`): a first 2-hour event created all three rows (topic 0% complete, overall
0%); completing chapter A accumulated to 3.5h and flipped both completions to 1.0; starting
chapter B made overall completion exactly 0.5 (1 of 2) at 4.5h; re-studying completed A left
both completions unchanged (ratchet); a backfilled 30-day-old session was logged with its true
old timestamp while `last_studied` stayed at the newer date; negative hours and a blank topic
raised `ValueError` with row counts unchanged; and a simulated commit failure rolled back the
session, topic, and overall writes together (the failed run's 9 hours nowhere in the table).
Test data cascade-deleted.

## Known gaps / next steps

- `daily_statistics` is not updated here — a statistics stage would bucket session hours into
  `(user, stat_date)` rows (and decide the timezone that defines a "day", which this service
  deliberately hasn't).
- `average_score` never changes — score tracking (rolling test/revision scores into
  `topic_progress`/`study_progress`) is a separate stage.
- Study completion's started-topics denominator understates true syllabus progress (10 finished
  chapters of a 30-chapter book reads 100% if only 10 were started) — honest to what the schema
  knows, but a syllabus source would change the meaning.
- Now called by `ProgressPipeline` (see [progress-pipeline.md](progress-pipeline.md)), which
  chains it with `ProgressAnalyticsService` and is exposed at `POST /api/v1/progress/study`
  (see [progress-api.md](progress-api.md)) — the "I studied this" endpoint now exists. The
  Study/Recall flows still don't record sessions through it (`POST /recall/revisions` writes
  revision history, not study sessions).
