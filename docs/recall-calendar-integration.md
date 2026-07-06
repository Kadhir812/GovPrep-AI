# Recall ↔ Google Calendar Integration

After a recall schedule is (re)generated, creates or updates one Google Calendar event
representing a topic's next revision date — and can delete it later. Composes two already-built,
mutually-unaware stages —
`RecallPipeline` ([recall-pipeline.md](recall-pipeline.md)) and `GoogleCalendarService`
([google-calendar-events.md](google-calendar-events.md)) — the same
composition-lives-in-one-place pattern as its sibling in `agents/orchestrator/`,
`PlannerCalendarSyncService` ([planner-calendar-integration.md](planner-calendar-integration.md)).
**Reuses the Calendar service** for every event write. **Does not calculate recall**: this class
never imports `ForgettingTrendService`, `RecallIntervalCalculator`, or `RecallService` directly
(confirmed by grep) — `RecallPipeline.run()` is called as one opaque black box, and its
`recommendation`/`schedule` are used exactly as returned.

## Why "create or update" needed new bookkeeping the Planner integration didn't

`PlannerCalendarSyncService` only ever creates events (a plan is approved once). Recall is
different: `RecallPipeline.run()` is re-invoked every time a revision completes
(`POST /recall/revisions`, see [recall-api.md](recall-api.md)), so the *same* topic's revision
reminder needs to move to a new date repeatedly, not accumulate duplicate events. Telling
"never synced" from "already has an event" requires remembering which Google event id belongs to
which `(user, topic)` — new state that belongs to neither the Recall Agent's schema
([recall-database.md](recall-database.md)) nor `GoogleCalendarService`, so it gets its own table,
owned by this integration.

## Workflow

```
generate_and_sync(user_id, topic_id, reference_date=None)
  -> RecallPipeline.run(user_id, topic_id, reference_date)        unchanged - see recall-pipeline.md
       -> RecallPipelineResult{recommendation, schedule}
  -> sync_event(recall_result)                                    the create-or-update half, callable on its own
       -> build a CalendarEvent from schedule.next_revision
       -> IRecallCalendarEventRepository.get_by_user_and_topic(schedule.user_id, schedule.topic_id)
            no row  -> GoogleCalendarService.create_event()  -> store the mapping row   (created=True)
            has row -> GoogleCalendarService.update_event()  -> update the mapping row  (created=False)
                         (404 on that event id -> create_event() instead - self-heal)   (created=True)
  -> RecallCalendarSyncResult{recall_result, calendar_event, created}

delete_event(user_id, topic_id)
  -> IRecallCalendarEventRepository.get_by_user_and_topic(user_id, topic_id)
       no row  -> return False                                    nothing to delete, not an error
       has row -> GoogleCalendarService.delete_event(user_id, mapping.calendar_event_id)
                    (CalendarEventNotFoundError swallowed - already gone is already the goal)
                  -> IRecallCalendarEventRepository.delete_by_user_and_topic(user_id, topic_id)
                  -> return True
```

`generate_and_sync(user_id, topic_id, reference_date)` is exactly `RecallPipeline.run()` then
`sync_event(recall_result)` — split into two public methods so a caller that runs the pipeline as
its own separate step (the Recall Graph's `recall_service` node, see
[recall-progress-integration.md](recall-progress-integration.md#recall-graph-graphsrecall_graphpy))
can sync afterward without running the pipeline a second time. `generate_and_sync()`'s own
behavior, verification, and callers (`POST /calendar/sync/recall`) are unchanged by the split.

`delete_event` is new: an explicit "stop reminding me about this topic" step a caller runs on its
own — nothing in this codebase calls it automatically (no route, no other service). It closes the
"no delete sync" gap this doc used to list.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Orchestrator | `backend/agents/orchestrator/recall_calendar_sync_service.py` | `RecallCalendarSyncService.generate_and_sync()` / `.sync_event()` / `.delete_event()` |
| Result entity | `backend/domain/entities/recall_calendar_sync_result.py` | `RecallCalendarSyncResult` |
| New table/model | `backend/db/models/orchestrator/recall_calendar_event.py`, migration `bb002a12c06a` | `RecallCalendarEventModel` (`recall_calendar_events`) — one row per `(user_id, topic_id)`, unique |
| Domain entity | `backend/domain/entities/recall_calendar_event_record.py` | `RecallCalendarEventRecord` |
| Domain interface | `backend/domain/interfaces/recall_calendar_event_repository.py` | `IRecallCalendarEventRepository` |
| Repository | `backend/repositories/postgres/recall_calendar_event_repository.py` | `SqlAlchemyRecallCalendarEventRepository` |
| Exception | `backend/core/exceptions/orchestrator.py` | `RecallCalendarEventNotFoundError` |

`recall_calendar_events` follows every established convention: UUID pk, indexed `ondelete=
"CASCADE"` FK to `users`, unique `(user_id, topic_id)` (the same one-row-per-key shape as
`recall_schedule`), timezone-aware timestamps with `onupdate` on `updated_at`, no
`relationship()`.

## Building the calendar event

- **Summary**: `"Revise: {topic_id}"` — simple and deterministic, matching the plain
  `"Revision"`/`"Mock Test"` labels `PlannerCalendarSyncService` uses.
- **Start/end**: a fixed `09:00 UTC` on `schedule.next_revision`, for a fixed
  `DEFAULT_REVISION_DURATION_HOURS = 1.0`. `RecallRecommendation` carries no time-of-day or
  duration signal at all ([recall-algorithm.md](recall-algorithm.md): only a date and an interval
  length), and `GoogleCalendarService` only accepts timed events, so both are reasoned defaults,
  named constants, one-line tunable — not derived from anything.
- **Timezone fixed to `"UTC"`**, for the identical reason
  [planner-calendar-integration.md](planner-calendar-integration.md) documents: no `tzdata`
  package is installed in this environment, and a per-user IANA zone would risk a datetime whose
  offset silently disagrees with its own declared zone label.
- These two constant blocks (`DEFAULT_*_START_HOUR`/`EVENT_TIMEZONE`) are declared independently
  in each orchestrator file rather than shared — the two integrations have no logical dependency
  on each other, and this small duplication (a constant, not behavior) avoids inventing a coupling
  neither file needs, the same reasoning `ProgressAnalyticsService` gives for re-declaring its own
  weak/strong thresholds instead of importing the Test Agent's.

## Create-or-update semantics

Keyed entirely on **this integration's own `recall_calendar_events` table**, never on searching
Google Calendar itself:

- **No existing row** → `create_event()`, then the mapping row is created with the returned
  event id. `created=True`.
- **An existing row** → `update_event()` with that stored event id, moving the same Google event
  to the new date. `created=False`. The mapping row is still written back (`calendar_event_id`
  unchanged in the normal case) so `updated_at` reflects the last successful sync.
- **Self-healing**: if `update_event()` 404s (`CalendarEventNotFoundError` — the linked event was
  deleted on Google's side out of band), this falls back to `create_event()` rather than
  propagating a confusing not-found for what should be a transparent create-or-update operation.
  The mapping row is updated in place (not duplicated) to point at the new event id, and
  `created=True` — an honest signal that a genuinely new Google resource now backs this topic,
  even though locally it's still "the same slot."

## Delete semantics

`delete_event(user_id, topic_id)` is single-event, not batch (unlike
`PlannerCalendarSyncService.delete_events(plan_id)`, which removes every task's event for a whole
plan) — Recall syncs exactly one revision event per `(user, topic)`, so there is exactly one to
remove. **No existing mapping row** → returns `False` immediately, no Google call attempted (the
caller's goal was already true). **An existing row** → deletes the Google event, then the mapping
row; a `CalendarEventNotFoundError` from Google (already deleted out of band) is swallowed rather
than propagated, since the caller's goal — no lingering revision event for this topic — is
already true either way. Returns `True` whenever a row existed, regardless of which Google-side
branch was taken.

## Failure handling

| Situation | Behavior |
|---|---|
| `RecallPipeline.run()` raises `InsufficientRecallHistoryError` | Propagates immediately — no calendar call attempted, no mapping row touched |
| User hasn't connected Google Calendar | `GoogleCalendarNotConnectedError` propagates from the first calendar call — no mapping row is created or updated (a half-written row would misrepresent "synced" state) |
| Google 404s an update | Self-heals via create (see above) |
| Any other Calendar API failure | Propagates unchanged — no partial-success counting here, unlike the Planner integration's per-task tally: there is exactly one event per sync, not a batch, so there's nothing to partially succeed |

## Verified behavior

**Unit**: `_build_event` produces `"Revise: {topic_id}"`, exactly `09:00 UTC` on the given date,
a 1-hour duration, and `"UTC"` timezone.

End-to-end against the **live Postgres container** (real `RecallService`,
`ForgettingTrendService`, `RecallIntervalCalculator`, `RecallPipeline`, and all three recall
repositories; a mocked Calendar API transport standing in for Google — no real credentials exist
in this environment, same posture as every other Google Calendar verification this session):

- A topic with **no revision history** raised `InsufficientRecallHistoryError` with the mocked
  Calendar API recording zero calls.
- After seeding one revision, the same topic for a **not-connected** user raised
  `GoogleCalendarNotConnectedError`, with SQL confirming **zero** `recall_calendar_events` rows —
  no half-written mapping state.
- For a **connected** user, the first sync issued exactly one `POST`, stored a mapping row with
  the returned event id, and reported `created=True`.
- A second sync (after a better revision) issued exactly one `PUT` to the **same** event id,
  reported `created=False`, and the mapping table still held exactly **one** row for that
  `(user, topic)` — moved in place, not duplicated.
- A third sync, with the mocked transport returning `404` on the `PUT` (simulating the event
  having been deleted on Google's side), issued `PUT` then `POST` in that order, reported
  `created=True`, updated the mapping row to the newly created event id, and the table still held
  exactly **one** row — self-healing confirmed, not a duplicate.

Cleanup cascade-deleted the seeded user and every recall/mapping row.

**Migration** `bb002a12c06a`: `alembic revision --autogenerate` against the live Postgres
container; `upgrade` applied cleanly; the table, its unique `(user_id, topic_id)` constraint, and
the CASCADE foreign key were confirmed via the applied migration; `downgrade`/re-`upgrade` cycled
cleanly; a final autogenerate drift check produced no new operations.

**Delete, against the live Postgres container** (real `SqlAlchemyRecallCalendarEventRepository`;
a duck-typed fake standing in for `GoogleCalendarService`):

- `delete_event` for a never-synced `(user, topic)` returned `False` with **zero** Google calls.
- Seeding a mapping row directly, then calling `delete_event`: returned `True`, issued exactly one
  `delete_event` call to the fake with the stored event id, and the mapping row was gone
  afterward (`get_by_user_and_topic` returned `None`).
- Repeating that with the fake raising `CalendarEventNotFoundError` on delete (simulating the
  event already gone on Google's side): still returned `True`, the exception was swallowed, and
  the local mapping row was still cleared.

## Known gaps / next steps

- Now wired into the API — `POST /api/v1/calendar/sync/recall` (see
  [calendar-api.md](calendar-api.md)) calls `generate_and_sync()` directly, and its response
  finally puts the `RevisionEvent` schema ([calendar-event-schemas.md](calendar-event-schemas.md))
  to use. `POST /api/v1/recall/generate` / `POST /api/v1/recall/revisions`
  ([recall-api.md](recall-api.md)) are deliberately unchanged and remain calendar-unaware.
  `delete_event` has no route at all yet — it exists as a library-level method only.
- Fixed `09:00 UTC` + 1-hour duration, no per-user timezone or configurable revision length —
  identical, deliberate gaps to [planner-calendar-integration.md](planner-calendar-integration.md).
- The self-heal path assumes a `404` specifically means "deleted" — any other reason
  `update_event` might 404 (e.g. a transient Google-side inconsistency) would also trigger a
  recreate, potentially leaving an orphaned old event on Google's side if the original still
  actually exists.
- No recall calculation changes of any kind, by explicit scope — this file only ever reads
  `RecallPipelineResult`; the forgetting-trend/interval algorithms
  ([recall-forgetting-trend.md](recall-forgetting-trend.md), [recall-algorithm.md](recall-algorithm.md))
  are completely untouched.
