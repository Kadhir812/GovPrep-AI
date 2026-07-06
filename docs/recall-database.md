# Recall Agent — Database

The Recall Agent's schema only: three SQLAlchemy models and one Alembic migration for tracking
what a user studied, how their revisions went, and when each topic is due next (spaced
repetition). Pure schema — no repositories, no service, no scheduling algorithm, and no API,
per this task's scope.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Models | `backend/db/models/recall/{study_session,revision_history,recall_schedule}.py` | `study_sessions`, `revision_history`, `recall_schedule` tables |
| Migration | `backend/db/migrations/versions/3e6eac9127f0_create_recall_agent_tables.py` | Creates all three tables |
| Schemas | `backend/api/v1/schemas/recall.py` | `StudySession`, `RevisionResult`, `RecallSchedule` Pydantic models |

All models follow the codebase's established conventions: UUID primary keys, indexed
`ondelete="CASCADE"` foreign keys to `users`, `DateTime(timezone=True)` with
`server_default=func.now()` (plus `onupdate` for `updated_at`), `String(50)` status columns, and
no `relationship()` declarations.

## Schema

```
users 1 -> N study_sessions     (append-only: one row per study event)
users 1 -> N revision_history   (append-only: one row per completed revision + its outcome)
users 1 -> N recall_schedule    (current state: one row per (user_id, topic_id), unique)
```

| Table | Columns beyond id/user_id/topic_id/timestamps |
|---|---|
| `study_sessions` | `studied_at` (event timestamp, server default `now()`), `study_hours` (nullable — added by the Progress schema, which shares this table; see [progress-database.md](progress-database.md#the-study_sessions-decision)) |
| `revision_history` | `revised_at`, `accuracy` (not null — the outcome of that revision), `confidence` (nullable — self-reporting is optional) |
| `recall_schedule` | `last_studied` (not null), `last_revision` (nullable), `next_revision` (`Date`, not null, indexed), `accuracy`/`confidence`/`difficulty` (nullable rolling current values), `missed_count` (not null, default 0), `status` (default `pending`), `updated_at` |

## Design decisions

- **Event logs vs. current state** — `study_sessions` and `revision_history` are append-only
  (no `updated_at`, rows never change), while `recall_schedule` is the mutable per-topic state
  updated in place: the same split as `plan_status` (history) vs. `study_plans.status` (current)
  in [planner-agent.md](planner-agent.md#design-decisions). The task's ten fields are allocated
  accordingly: per-event measures (`accuracy`, `confidence` at that revision) live on
  `revision_history`; everything describing "how is this topic doing right now"
  (`last_studied`, `last_revision`, `next_revision`, rolling `accuracy`/`confidence`,
  `missed_count`, `difficulty`, `status`) lives on `recall_schedule`.
- **`topic_id` is `String(255)`, not a foreign key** — no `topics` table exists anywhere in this
  schema, and topics everywhere else are strings: `questions.topic` (`String(255)`,
  [test-agent.md](test-agent.md#database)), the Test Agent's analytics weak/strong topic labels,
  and chunk `section`/`heading` labels. This column carries that same vocabulary (e.g.
  `"8.1 Liberalism"`). Inventing a UUID topic id would reference an entity nothing in the system
  can produce today; if a real `topics` table arrives later, migrating a string column to an FK
  is a contained change.
- **One row per `(user_id, topic_id)` in `recall_schedule`** — enforced by
  `uq_recall_schedule_user_id_topic_id`, so "what's due" queries never have to deduplicate
  competing schedule rows. Re-studying a topic updates the row, it doesn't add one.
- **`next_revision` is a `Date`, not a timestamp** — "revise on this day", the same
  day-granularity as `daily_plans.plan_date`; it is indexed because "what's due on/before
  today" is this table's primary query. `last_studied`/`last_revision` stay full timestamps
  since they record actual moments.
- **`accuracy`/`confidence`/`difficulty` are nullable on `recall_schedule`** — a topic that's
  been studied but never revised has no measured accuracy yet; reporting the truth (`NULL`)
  beats fabricating a 0.0 that would read as "always wrong", the same honesty policy as
  `progress_percent` ([knowledge-base-api.md](knowledge-base-api.md#processing-progress)).
- **Status vocabularies are unconstrained `String(50)`** — `recall_schedule.status` defaults to
  `pending`; the value set belongs to the future Recall service, same precedent as
  `test_attempts.status` and the planner statuses (no Postgres enum).

## Repositories

Repository-pattern access, one `SqlAlchemy*Repository` per table behind an `I*Repository`
interface (`domain/interfaces/{study_session,revision_history,recall_schedule}_repository.py`),
persistence only — no interval math, no trend analysis, no scheduling policy anywhere in this
layer:

| Operation | Method | Notes |
|---|---|---|
| Save schedule | `IRecallScheduleRepository.create(user_id, topic_id, last_studied, next_revision, ...)` | Optional fields default to the column defaults (`pending`, `missed_count=0`, `None`s); a second save for the same `(user, topic)` violates the unique constraint — update the existing row instead |
| Update schedule | `IRecallScheduleRepository.update(schedule: RecallScheduleRecord)` | Takes the whole record: callers load, `dataclasses.replace()` what changed, and pass the result — no per-field argument list to zip against the wrong columns. Writes only mutable state (identity fields and `created_at` are never written; `updated_at` bumps via `onupdate`). Unknown id raises `RecallScheduleNotFoundError` |
| Load history | `IStudySessionRepository.list_by_user_and_topic(user_id, topic_id)` | Oldest-first |
| Load revision history | `IRevisionHistoryRepository.list_by_user_and_topic(user_id, topic_id)` | Oldest-first |

Verified against the live Postgres container: create applied column defaults and round-tripped
identically through `get_by_user_and_topic`; update persisted every mutable field across
sessions while preserving `id`/`created_at` and bumping `updated_at`; an unknown id raised
`RecallScheduleNotFoundError`; a duplicate `(user, topic)` create was rejected by
`uq_recall_schedule_user_id_topic_id`; both history loads returned seeded rows oldest-first.
Test data cascade-deleted.

## Pydantic schemas

`api/v1/schemas/recall.py` defines one Pydantic model per table — `StudySession`,
`RevisionResult` (mirrors `revision_history`), `RecallSchedule` — schemas only, no routes; they
sit ready for whatever future Recall endpoints arrive, the same way the tables sit ready for
repositories. All three set `from_attributes`, so they validate directly off SQLAlchemy model
instances (or future domain entities) without hand-mapping fields.

Field constraints are data-validity bounds, not business rules: `accuracy`/`confidence` bounded
to `[0, 1]` (a value outside that range is malformed, not a policy call), `missed_count >= 0`,
`topic_id`/`status` non-blank with lengths matching their columns. `status` and `difficulty`
values remain unconstrained strings — their vocabulary still belongs to the future Recall
service, consistent with the schema-level decision above.

Verified directly: all three schemas validate from SQLAlchemy model instances; out-of-range
`accuracy`/`confidence`, negative `missed_count`, and blank `topic_id`/`status` are rejected
with `ValidationError`; and a `RecallSchedule` JSON round-trip
(`model_dump_json` → `model_validate_json`) reproduces the original exactly.

## Verified behavior

Migration `3e6eac9127f0` was generated by a real `alembic revision --autogenerate` (models
registered in `db/migrations/env.py` first) and exercised against the live Postgres container:
`upgrade` applied cleanly; every column/type/nullability, all three CASCADE foreign keys, and
the unique constraint were confirmed via `information_schema`; real rows were inserted into all
three tables; a duplicate `(user_id, topic_id)` insert into `recall_schedule` was rejected by
the unique constraint; deleting the test user cascade-removed all three rows;
`downgrade`/re-`upgrade` cycle ran cleanly; and a final autogenerate drift check produced an
empty migration (deleted after confirming), so the models and database match exactly.

## Known gaps / next steps

- `recall_schedule` now has a real writer (`RecallPipeline`, see
  [recall-pipeline.md](recall-pipeline.md)), and `revision_history` gained one with the API
  (`IRevisionHistoryRepository.create`, called by `POST /api/v1/recall/revisions` — see
  [recall-api.md](recall-api.md)). Still without writers: `study_sessions`; nothing increments
  `missed_count`.
- The interval policy now exists — `RecallIntervalCalculator`
  (see [recall-algorithm.md](recall-algorithm.md)) computes `next_revision` from
  accuracy/confidence/difficulty/gap/misses — but nothing wires it to these tables yet: no
  service reads `recall_schedule`, runs the calculator after a revision, or writes back
  `next_revision`/`missed_count`.
- `topic_id` strings are only as consistent as their producers — the same topic written as
  `"8.1 Liberalism"` and `"8.1  Liberalism"` would be two schedule rows; normalization rules
  belong to whichever service writes these tables.
- Nothing links a study session to the Study Agent, or a revision to a Test Agent attempt —
  no FK to `test_attempts`; attribution is by `(user_id, topic_id)` convention only.
