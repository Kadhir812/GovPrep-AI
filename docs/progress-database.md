# Progress Service — Database

The Progress Service's schema only: three new SQLAlchemy models plus one extension to a shared
table, with one Alembic migration. Tracks how much a user studies, how complete each topic is,
and per-day statistics. Pure schema — no repositories, no service, no aggregation logic, and no
API, per this task's scope.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Models | `backend/db/models/progress/{study_progress,topic_progress,daily_statistic}.py` | `study_progress`, `topic_progress`, `daily_statistics` tables |
| Shared table | `backend/db/models/recall/study_session.py` | `study_sessions` gains `study_hours` (see below) |
| Migration | `backend/db/migrations/versions/1eeb5ff9bc15_*.py` | Creates the three tables, adds the column |
| Schemas | `backend/api/v1/schemas/progress.py` | `StudyProgress`, `TopicProgress`, `DailyStatistics` Pydantic models |

All models follow the established conventions: UUID primary keys, indexed CASCADE FKs to
`users`, timezone-aware timestamps with `onupdate` on `updated_at`, no `relationship()`.

## The `study_sessions` decision

The task asked for four tables including `study_sessions` — but that table **already exists**,
created by the Recall Agent ([recall-database.md](recall-database.md)) as the append-only log of
study events. Two tables can't share a name, and a `progress_study_sessions` twin would split
the same fact ("the user studied topic X at time T") across two stores that would inevitably
drift. So `study_sessions` is treated as **shared infrastructure**: it gained the one field
Progress needs — `study_hours` (nullable `Float`; a session can be logged without a measured
duration) — and stays where it lives. The `StudySessionRecord` entity, its repository mapping,
and the `StudySession` Pydantic schema were extended in the same step so the column is visible
at every layer.

## Schema

```
users 1 -> 1 study_progress     (overall roll-up: unique per user)
users 1 -> N topic_progress     (current state per (user_id, topic_id), unique)
users 1 -> N daily_statistics   (one row per (user_id, stat_date), unique)
users 1 -> N study_sessions     (shared event log, now with study_hours)
```

| Table | Columns beyond id/user_id/timestamps |
|---|---|
| `study_progress` | `study_hours` (total, default 0), `completion` (default 0), `average_score` (nullable), `last_studied` (nullable) |
| `topic_progress` | `topic_id` (`String(255)`), `study_hours`, `completion`, `average_score` (nullable), `last_studied` (nullable) |
| `daily_statistics` | `stat_date` (`Date`, indexed), `study_hours`, `average_score` (nullable) |

## Design decisions

- **Three granularities, updated in place** — overall (`study_progress`), per-topic
  (`topic_progress`), per-day (`daily_statistics`) — each answerable without scanning the
  event log; `study_sessions` remains the append-only source those roll-ups would be computed
  from. Same event-log vs. current-state split as `revision_history` vs. `recall_schedule`.
- **`completion` and `average_score` are fractions in [0, 1]** — the `accuracy`/`confidence`
  convention from the recall schema, not the Test Agent's 0–100 `score_percent`; one convention
  for all new-agent fractional columns.
- **`average_score` and `last_studied` are nullable** — a new user/topic/day has no scores and
  no study events; `NULL` beats a fabricated 0 that would read as "scored zero" (the
  established honesty policy).
- **`topic_id` is the same opaque `String(255)` vocabulary** as the recall tables — still no
  `topics` table anywhere.
- **`stat_date` is a `Date` and indexed** — "this week's statistics" is a range scan, the same
  day-granularity reasoning as `recall_schedule.next_revision`.
- **Uniqueness carries the semantics**: one roll-up per user (`study_progress.user_id` unique
  index), one state row per `(user, topic)`, one row per `(user, day)` — re-recording updates,
  never duplicates.

## Repositories

Repository-pattern access, one `SqlAlchemy*Repository` per table behind an `I*Repository`
interface, persistence only — **no analytics**: no SUM/AVG aggregation queries anywhere in this
layer; rolling events up into these tables (and any statistics computation) belongs to the
future Progress service.

| Layer | Path |
|---|---|
| Domain entities | `backend/domain/entities/{study_progress,topic_progress,daily_statistic}_record.py` |
| Interfaces | `backend/domain/interfaces/{study_progress,topic_progress,daily_statistic}_repository.py` |
| Repositories | `backend/repositories/postgres/{study_progress,topic_progress,daily_statistic}_repository.py` |
| Exceptions | `backend/core/exceptions/progress.py` — one NotFound per table |

| Operation | Methods |
|---|---|
| Create | `create(...)` on each repository, optional fields defaulting to the column defaults |
| Update | `update(record)` — whole-record contract (load → `dataclasses.replace()` → update), same rationale as `IRecallScheduleRepository.update`; identity/`created_at` never written, unknown id raises the per-table NotFound |
| Get progress | `IStudyProgressRepository.get_by_user(user_id)` |
| Get topic progress | `ITopicProgressRepository.get_by_user_and_topic` + `list_by_user` (ordered by topic) |
| Get statistics | `IDailyStatisticRepository.get_by_user_and_date` + `list_by_user(user_id, start_date=None, end_date=None)` — oldest-first, inclusive bounds, the range read the `stat_date` index anticipates |

Verified against the live Postgres container: create/get/update round-trips on all three tables
(id/`created_at` preserved, values persisted across sessions); `list_by_user` ordering; the
date-range filter returning exactly the bounded days; unknown-id updates raising each table's
own NotFound exception; and duplicate roll-up/topic/day creates rejected by the three
uniqueness constraints. Test data cascade-deleted.

## Pydantic schemas

`api/v1/schemas/progress.py` defines one model per table — `StudyProgress`, `TopicProgress`,
`DailyStatistics` — schemas only, no routes, same posture as the recall schemas
([recall-database.md](recall-database.md#pydantic-schemas)). All three set `from_attributes`
(validate directly off SQLAlchemy models / future domain entities). Constraints are
data-validity bounds, not business rules: `completion`/`average_score` in `[0, 1]`,
`study_hours >= 0`, `topic_id` non-blank. Verified directly: all three validate from ORM
instances; out-of-range completion/score/hours and blank `topic_id` raise `ValidationError`;
JSON round-trips reproduce records exactly.

## Verified behavior

Migration `1eeb5ff9bc15` was a real `alembic revision --autogenerate` (models registered in
`env.py` first) exercised against the live Postgres container: `upgrade` → `downgrade` →
re-`upgrade` all ran cleanly; every column/type/nullability confirmed via `information_schema`;
all three CASCADE FKs confirmed; `study_sessions.study_hours` present and nullable; real rows
inserted into all four tables (including a session with hours); all three uniqueness rules
rejected duplicates (second roll-up per user, second `(user, topic)` row, second `(user, day)`
row); an update bumped `updated_at`; deleting the test user cascade-removed rows from all four
tables; and a final autogenerate drift check produced an empty migration (deleted after
confirming).

## Known gaps / next steps

- `StudyTrackingService` (see [study-tracking-service.md](study-tracking-service.md)) now
  writes `study_sessions`, `topic_progress`, and `study_progress` — the first real writer.
  `daily_statistics` still has none, and `average_score` is never populated (score tracking is
  a separate stage). The roll-ups also now have a read-side consumer:
  `ProgressAnalyticsService` (see [progress-analytics.md](progress-analytics.md)).
- No aggregation logic — nothing rolls `study_sessions`/test scores/revision outcomes up into
  these tables; who updates them (a Progress service on each event, or a periodic recompute) is
  the open design decision.
- Nothing writes `study_sessions` rows either — the shared log still has no producer
  (unchanged from [recall-api.md](recall-api.md#known-gaps--next-steps)).
- `completion`'s denominator is undefined at the schema level — "percent of what" (syllabus
  units? planned topics?) belongs to the future Progress service.
