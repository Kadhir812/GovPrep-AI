# Planner ↔ Google Calendar Integration

After a study plan is approved, creates one Google Calendar event per study task — and can update
or delete those events later. Composes already-built, mutually-unaware stages — `ApprovalService`
([planner-agent.md](planner-agent.md#approval-lifecycle)) and `GoogleCalendarService`
([google-calendar-events.md](google-calendar-events.md)) — rather than modifying either:
`ApprovalService`'s own docstring says "no calendar integration and no MCP anywhere in this
service" and stays true; `GoogleCalendarService` still has no idea a Planner exists. **Reuses
OAuth**: every event is created/updated/deleted through `GoogleCalendarService`, which itself
reuses `GoogleCalendarAuthService.get_valid_access_token()` — this integration never touches a
token, the OAuth client, or the token repository. **No Recall**: nothing here imports
`agents/recall` or writes to any recall table (confirmed by grep) — a revision day becoming a
recall-schedule entry is a deliberately separate integration this class does not make. The
create-or-update-or-delete shape below (own `planner_calendar_events` bookkeeping table) was
arrived at independently for the Planner's task-per-day model — not by importing or copying
`RecallCalendarSyncService`'s code, even though the two integrations look similar.

## Why this lives in `agents/orchestrator/`, not inside either stage

The same composition-lives-in-one-place pattern as `RagPipeline` over retrieval/prompt/answer/
citation stages (none of which know about each other) or `RagRetrievalService` being shared by
the Study and Test Agents without either owning it. `agents/orchestrator/` existed as an empty
placeholder before this task — this is its first tenant. Keeping the integration here rather
than folding calendar calls into `ApprovalService.approve()` preserves both stages' independent
testability and their documented "doesn't know about X" invariants.

## Workflow

```
approve_and_sync(plan_id)
  -> ApprovalService.approve(plan_id)              draft -> active, commits on its own
  -> sync_events(plan)                             create-or-update half, callable on its own
       -> IDailyPlanRepository.list_by_study_plan_id     read back every daily_plans row
       -> for each row, for each (task_index, task) in enumerate(row.tasks):
            -> build a CalendarEvent (fixed 09:00 UTC start, task's hours as duration)
            -> IPlannerCalendarEventRepository.get_by_daily_plan_and_task(row.id, task_index)
                 no row  -> GoogleCalendarService.create_event()  -> store the mapping row
                 has row -> GoogleCalendarService.update_event()  -> update the mapping row
                              (404 on that event id -> create_event() instead - self-heal)
  -> PlanCalendarSyncResult{plan, created_events, failed_task_count}

delete_events(plan_id)
  -> IPlannerCalendarEventRepository.list_by_study_plan_id(plan_id)   every event ever synced, by plan
  -> for each mapping row: GoogleCalendarService.delete_event(mapping.user_id, mapping.calendar_event_id)
       (CalendarEventNotFoundError swallowed - already gone on Google's side is already the goal)
  -> IPlannerCalendarEventRepository.delete_by_study_plan_id(plan_id)  clear all mapping rows
  -> returns how many events were deleted
```

`approve_and_sync(plan_id)` is exactly `approve()` then `sync_events(plan)` — split into two public
methods so a caller that performs approval as its own separate step (the Planner Graph's
`approval_check` node, see [planner-graph](#planner-graph-graphsplanner_graphpy)) can sync
afterward without calling `approve()` a second time, which isn't idempotent and would raise
`InvalidPlanTransitionError`. `approve_and_sync()`'s own behavior, verification, and callers
(`POST /calendar/sync/plan/{plan_id}`) are unchanged by the split.

`sync_events` is now genuinely idempotent per `(daily_plan_id, task_index)`: calling it twice for
the same, unchanged daily_plan rows updates the same two Google events in place rather than
creating duplicates — this closes the "no idempotency guard" gap this doc used to list, for the
one case (repeated sync of the same rows) where it's actually solvable; see "Known gaps" below for
what's still open. `delete_events(plan_id)` is a new, separate capability: an explicit "unsync"
step a caller runs on its own — it is **not** invoked automatically by `ApprovalService.regenerate()`
or anything else; that coupling is left to whoever calls both, the same "compose, don't merge"
boundary `approve_and_sync` already keeps with `ApprovalService.approve()`.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Orchestrator | `backend/agents/orchestrator/planner_calendar_sync_service.py` | `PlannerCalendarSyncService.approve_and_sync()` / `.sync_events()` / `.delete_events()` |
| Result entity | `backend/domain/entities/plan_calendar_sync_result.py` | `PlanCalendarSyncResult` |
| New read method | `IDailyPlanRepository.list_by_study_plan_id` / `SqlAlchemyDailyPlanRepository` | Closes the read-side gap `create_many` never had a counterpart for (see [planner-agent.md](planner-agent.md#known-gaps--next-steps)) |
| New record entity | `backend/domain/entities/daily_plan_record.py` | `DailyPlanRecord` — the persisted-record shape of a `daily_plans` row, the same role `ChunkRecord` plays for chunks |
| New table/model | `backend/db/models/orchestrator/planner_calendar_event.py`, migration `e09002b552be` | `PlannerCalendarEventModel` (`planner_calendar_events`) — one row per `(daily_plan_id, task_index)`, unique |
| Domain entity | `backend/domain/entities/planner_calendar_event_record.py` | `PlannerCalendarEventRecord` |
| Domain interface | `backend/domain/interfaces/planner_calendar_event_repository.py` | `IPlannerCalendarEventRepository` |
| Repository | `backend/repositories/postgres/planner_calendar_event_repository.py` | `SqlAlchemyPlannerCalendarEventRepository` |
| Exception | `backend/core/exceptions/orchestrator.py` | `PlannerCalendarEventNotFoundError` (added alongside `RecallCalendarEventNotFoundError`) |

`planner_calendar_events` follows every established convention: UUID pk, indexed `ondelete=
"CASCADE"` FKs (to both `study_plans` and `users`), unique `(daily_plan_id, task_index)`,
timezone-aware timestamps with `onupdate` on `updated_at`, no `relationship()`. `study_plan_id` is
a real FK the row cascades with; `daily_plan_id` is deliberately plain data, not a FK — a plan
regenerate deletes and recreates every `daily_plans` row with new ids, and this table needs
`calendar_event_id` to stay reachable (via the stable `study_plan_id`) after that so `delete_events`
can still find and remove the old Google events, which an FK-cascade from `daily_plans` would
prevent (the rows would vanish before their Google-side counterparts could be cleaned up).

## What "one study task" means

`DailyPlanModel.tasks` is a JSONB list — `[{"type": day_type, "subject": ..., "hours": ...}]` —
written once per `daily_plans` row by `SqlAlchemyDailyPlanRepository.create_many`
([planner-agent.md](planner-agent.md)). Today `StudyPlanGenerator` always emits exactly one dict
per day, but the column is a list, so this integration iterates every item inside every row's
`tasks` rather than assuming one-per-row — "one event per study task" holds for the schema's
actual shape, not just today's degenerate single-item case, with zero schema change needed if a
future day ever carries more than one task.

## Building the calendar event

- **Summary**: `"Study: {subject}"` for a study task, `"Revision"` for a revision day,
  `"Mock Test"` for a mock-test day (`day_type` constants from
  `domain.entities.study_schedule`), falling back to the subject or `"Study Task"` for anything
  unrecognized — best-effort display text, not a validated contract, same posture as
  `build_citation_label`.
- **Start/end**: a fixed `09:00 UTC` on the task's `plan_date`, for the task's `hours` as
  duration. The Planner has never produced a time-of-day (`PlannedDay` only carries `plan_date` +
  `hours`), and `GoogleCalendarService` only accepts timed events
  ([google-calendar-events.md](google-calendar-events.md)'s "timed events only" scope), so a
  fixed daily start is the only way to satisfy that shape.
- **Timezone fixed to `"UTC"`**, not a per-user IANA zone — this environment's Python has no
  `tzdata` package installed, and building a datetime whose UTC offset silently disagreed with a
  declared zone label (e.g. `"Asia/Kolkata"`) would be a worse, quieter bug than always using
  UTC. A documented gap, not a shortcut taken silently.

## Failure handling

Two genuinely different failure modes, handled differently:

- **`ApprovalService.approve()` itself fails** (`PlanNotFoundError`, `InvalidPlanTransitionError`)
  — propagates immediately, before any daily plan is read or any event attempted.
- **The user hasn't connected Google Calendar** — the *first* `create_event` call raises
  `GoogleCalendarNotConnectedError`; every other task would fail identically, so this propagates
  immediately rather than looping through 9 more guaranteed failures. Critically, **the approval
  already committed** before any calendar call was attempted (`ApprovalService.approve()` commits
  its own transaction internally) — so a raised `GoogleCalendarNotConnectedError` here does not
  and cannot undo the plan's `active` status. This mirrors the established
  Postgres-commits-first, external-side-effect-is-best-effort-after ordering from
  `DocumentIngestionPipeline`'s vector cleanup and the Knowledge Base API's delete flow.
- **A per-task Google API failure** (`GoogleCalendarApiError` — a transient or one-off failure
  for that specific event, with the user genuinely connected) is **counted, not raised** — one
  bad task doesn't abort the remaining ones, the same policy as `TestGeneratorService` dropping a
  malformed question rather than failing the whole generation. `PlanCalendarSyncResult.
  failed_task_count` reports the truth rather than fabricating full success.

## Verified behavior

**Unit**: `_build_summary` produces the right label for each `day_type` (including the
unrecognized-type fallback); `_build_event` produces exactly `09:00 UTC` on the given
`plan_date`, `end = start + hours`, and `timezone == "UTC"`.

End-to-end against the **live Postgres container** (real `StudyPlanGenerator`, `PlannerService`,
`ApprovalService`, and all five planner repositories; a stubbed Calendar API transport standing
in for Google, same posture as [google-calendar-events.md](google-calendar-events.md)'s own
verification since no real Google credentials exist in this environment):

- A 10-day draft plan (2 subjects, producing 8 study + 1 revision + 1 mock-test daily rows per
  [planner-agent.md](planner-agent.md#planning-algorithm)) was created, then synced for a
  never-connected user: `approve_and_sync` raised `GoogleCalendarNotConnectedError`, the mocked
  Calendar API recorded **zero** calls, and a direct SQL read confirmed the plan's status was
  still bumped to `active` — proving the approval was not rolled back by the calendar failure.
- A second identical plan, synced for a connected user, returned exactly 10 created events (one
  per daily task) and `failed_task_count == 0`, with every Calendar API call bearing the exact
  reused access token from the stored (fake) Google Calendar token.
- Re-running `approve_and_sync` on the now-active plan raised `InvalidPlanTransitionError` before
  any calendar call; an unknown plan id raised `PlanNotFoundError`.
- A third plan synced against a Calendar API mock that failed every 3rd call (500) returned
  exactly 7 created events and `failed_task_count == 3` out of 10 tasks, with the plan still
  correctly `active` — proving per-task failures don't abort the run or the already-committed
  approval.

Cleanup cascade-deleted the seeded user, all three plans, and every `daily_plans` row.

**Update/Delete, against the live Postgres container** (real `SqlAlchemyDailyPlanRepository` and
`SqlAlchemyPlannerCalendarEventRepository`; a duck-typed fake standing in for
`GoogleCalendarService`, same posture as every other Calendar verification in this project — no
real Google credentials exist here):

- A plan with 2 daily tasks, synced for the first time, created exactly 2 Google events and 2
  `planner_calendar_events` rows.
- Syncing the *same* daily_plan rows again called `update_event` (not `create_event`) for both
  tasks, and the mapping table still held exactly the same 2 rows (same ids) — updated in place,
  not duplicated.
- A third sync, with the fake Calendar API returning a 404 on one task's `update_event` call
  (simulating that event having been deleted on Google's side), issued `update` then `create` for
  that task and `update` for the other — self-healing confirmed, same pattern
  `RecallCalendarSyncService` independently arrived at.
- `delete_events(plan_id)` issued exactly one `delete_event` call per remaining mapping row and
  left the mapping table with **zero** rows for that plan afterward.

**Migration `e09002b552be`**: `alembic revision --autogenerate` against the live Postgres
container detected only the intended table and its three indexes; `upgrade` applied cleanly;
`downgrade`/re-`upgrade` cycled cleanly; a final autogenerate drift check produced no new
operations.

## Planner Graph (`graphs/planner_graph.py`)

`build_planner_graph(planner_pipeline, approval_service, planner_calendar_sync_service)` compiles
`START -> planner_service -> approval_check -> calendar_sync -> END` over the shared `GraphState`
(`graphs/state.py`): `planner_service` calls `PlannerPipeline.run()` (draft), `approval_check`
calls `ApprovalService.approve()` (draft -> active), `calendar_sync` calls this file's
`sync_events()` (not `approve_and_sync()` — the plan is already active by then; now
create-or-update, unchanged call signature). Each node overwrites `state["response"]` with its
own result for the next node to read. No business logic of its own — same posture as
`graphs/study_graph.py`. Verified against fakes for all three services: the right arguments
reached each call in order, and the final `response` was the `PlanCalendarSyncResult`-shaped
output of `sync_events`. `delete_events()` is not wired into this graph — the graph only ever
syncs forward, never unsyncs.

Now wired to `POST /api/v1/orchestrator/query` (see [orchestrator-api.md](orchestrator-api.md)) —
its own live-server verification found that `exam_date`/`start_date` arrive as plain JSON strings
over real HTTP, not `date` objects; `call_planner_service` now runs them through a small
`_coerce_date` helper (ISO-8601 string -> `date`, pass-through if already a `date`) before calling
`PlannerPipeline.run()`. Mechanical JSON-boundary type reconstruction, not a new business
decision — the same thing a typed Pydantic schema field would have done automatically, which this
generic endpoint deliberately doesn't have.

## Known gaps / next steps

- Now wired into the API — `POST /api/v1/calendar/sync/plan/{plan_id}` (see
  [calendar-api.md](calendar-api.md)) calls `approve_and_sync()` directly.
  `POST /api/v1/plans/{plan_id}/approve` ([planner-agent.md](planner-agent.md#api)) is
  deliberately unchanged and still calls `ApprovalService.approve()` alone — a caller picks which
  behavior (with or without the calendar side effect) by which endpoint it calls.
- All-day events, recurrence, and per-user timezones are exactly the gaps
  [google-calendar-events.md](google-calendar-events.md) already documents — this integration
  inherits them unchanged.
- Update/Delete exist now but aren't wired to any route or to `ApprovalService.regenerate()` —
  `sync_events` self-updates on repeated calls, and `delete_events(plan_id)` exists as a standalone
  method, but nothing calls `delete_events` before/after a regenerate automatically. A future task
  would decide who calls it (a new API endpoint, or `regenerate` itself) — deliberately left open
  rather than guessed at here, since auto-wiring into `ApprovalService.regenerate()` would be a
  bigger coupling decision than "add update/delete support" asked for.
- No idempotency guard against a genuinely concurrent duplicate call (e.g. two simultaneous client
  retries both reading "no existing mapping row" before either writes one) — the common
  already-active-plan retry case is still caught by `ApprovalService.approve()`'s own
  `InvalidPlanTransitionError`, but a race within `sync_events` itself isn't guarded by a DB-level
  constraint beyond the mapping table's own unique `(daily_plan_id, task_index)` index (which
  would surface as an integrity error, not a silent duplicate, if it ever happened).
- No Recall integration, by explicit scope — a revision day here creates a "Revision" calendar
  event only; it does not create or touch any `recall_schedule` row.
