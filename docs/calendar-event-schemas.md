# Calendar Event Pydantic Models

Three Pydantic models — `CalendarEvent`, `StudyTaskEvent`, `RevisionEvent` — in
`backend/api/v1/schemas/calendar_events.py`. **Schemas only**: no route reads or writes them, and
no business logic lives here — pure data shape, the same "schemas ahead of their API" posture
[recall-database.md](recall-database.md#pydantic-schemas) and
[progress-database.md](progress-database.md#pydantic-schemas) shipped in before their own routes
existed.

## Models

| Model | Mirrors / pairs | Used by (not yet wired) |
|---|---|---|
| `CalendarEvent` | `domain.entities.calendar_event.CalendarEvent` 1:1 | [google-calendar-events.md](google-calendar-events.md) |
| `StudyTaskEvent` | One Planner study task's context (`plan_date`/`day_type`/`subject`/`hours` — the shape of one item inside a `daily_plans` row's `tasks` JSONB) + the `CalendarEvent` created for it | [planner-calendar-integration.md](planner-calendar-integration.md) |
| `RevisionEvent` | One recall topic's `topic_id`/`next_revision` + the `CalendarEvent` created or updated for it | [recall-calendar-integration.md](recall-calendar-integration.md) |

`StudyTaskEvent`/`RevisionEvent` each nest a `CalendarEvent` rather than flattening its fields —
reuse over duplication, the same instinct `StudyAgentState` follows by embedding `ProcessedQuery`/
`ScoredChunk`/`SourceCitation` directly rather than redefining local equivalents.

## Field bounds

All three set `from_attributes = True`, so they validate directly off the domain entity
(`CalendarEvent`) or off any plain attribute-bearing object providing the right shape
(`StudyTaskEvent`/`RevisionEvent` — since no single existing entity carries their combined shape
yet, a future assembler builds one). Constraints are data-validity bounds, not business rules,
matching every other schema file's convention: `summary`/`timezone`/`day_type` non-blank,
`hours >= 0.0`, `topic_id` non-blank and ≤ 255 chars (the same length as every other `topic_id`
column in this schema).

## Why no assembling service was added

Nothing today produces a `StudyTaskEvent`- or `RevisionEvent`-shaped object —
`PlanCalendarSyncResult.created_events` is a flat `tuple[CalendarEvent, ...]` with no per-task
context attached, and `RecallCalendarSyncResult` carries one `CalendarEvent` with no topic
context attached either (see [planner-calendar-integration.md](planner-calendar-integration.md),
[recall-calendar-integration.md](recall-calendar-integration.md)). Building that pairing logic
was explicitly out of scope here ("No business logic") — these models are declared ready for
whichever future route/service assembles the pairing, the same way the recall/progress Pydantic
schemas sat ready for repositories and routes that arrived later.

## Verified behavior

Verified directly (no database, no API):

- `CalendarEvent` validates from a real `domain.entities.calendar_event.CalendarEvent` instance;
  a JSON round-trip (`model_dump_json` → `model_validate_json`) reproduces it exactly; a blank
  `summary` and a blank `timezone` are both rejected with `ValidationError`.
- `StudyTaskEvent` validates from a plain attribute-bearing object (`types.SimpleNamespace`, not
  a dict) whose `event` attribute is a real `CalendarEvent` domain entity — proving
  `from_attributes` resolves the nested field recursively, not just the outer one — and also
  constructs directly from a dict (the everyday path, with `event` as a nested dict); JSON
  round-trips exactly; a blank `day_type` and a negative `hours` are both rejected.
- `RevisionEvent` validates the same way (attribute object with a nested `CalendarEvent`); JSON
  round-trips exactly; a blank `topic_id` and one exceeding 255 characters are both rejected.

## Known gaps / next steps

- `RevisionEvent` is now wired in — `POST /api/v1/calendar/sync/recall`
  ([calendar-api.md](calendar-api.md)) returns one directly, since that endpoint's single-event,
  single-topic shape makes the pairing unambiguous. `CalendarEvent` is also now used, inside
  `SyncPlanResponse`'s flat `created_events` list on the same API.
- `StudyTaskEvent` is still unused — `POST /api/v1/calendar/sync/plan/{plan_id}`'s batch response
  deliberately does not pair each created event back to its source task, since that pairing isn't
  safely reconstructable once any task has failed (see [calendar-api.md](calendar-api.md)'s Sync
  Plan section) without changing `PlannerCalendarSyncService`'s own return shape.
- `StudyTaskEvent.day_type` is an unconstrained string mirroring
  `domain.entities.study_schedule`'s constants (`study`/`revision`/`mock_test`) rather than a
  `Literal` — matching this codebase's convention of leaving status/type vocabularies as
  unconstrained strings at the schema level (e.g. `recall_schedule.status`,
  `test_attempts.status`).
