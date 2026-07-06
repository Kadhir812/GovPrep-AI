# Calendar API

Four endpoints under `/api/v1/calendar`, all requiring a Bearer token, all reusing already-built
services with **no business logic of their own** — each route calls exactly one existing
service/repository method and maps its exceptions to status codes, the same convention every
other API doc in this codebase states explicitly.

## Endpoints

| Method | Path | Backs onto |
|---|---|---|
| POST | `/calendar/connect` | `GoogleCalendarAuthService.get_authorization_url()` — identical call to the existing `GET /integrations/google-calendar/authorize` (see [google-calendar-auth.md](google-calendar-auth.md)) |
| DELETE | `/calendar/disconnect` | `IGoogleCalendarTokenRepository.get_by_user_id` + `.delete_by_user_id` (new method) — repository-direct, too simple a lookup+delete for a service |
| POST | `/calendar/sync/plan/{plan_id}` | `PlannerCalendarSyncService.approve_and_sync()` (see [planner-calendar-integration.md](planner-calendar-integration.md)) |
| POST | `/calendar/sync/recall` | `RecallCalendarSyncService.generate_and_sync()` (see [recall-calendar-integration.md](recall-calendar-integration.md)) |

## Why Connect doesn't duplicate the OAuth callback

Google's redirect must land at the app's one configured `GOOGLE_REDIRECT_URI`
(`/api/v1/integrations/google-calendar/callback`) — building a second callback under
`/calendar/*` would mean reconfiguring that setting or running two parallel, half-duplicated OAuth
handshakes for no benefit. `POST /calendar/connect` reuses
`GoogleCalendarAuthService.get_authorization_url()` exactly (same call the existing `/authorize`
route makes) so this API surface has its own action-named entry point, but Google still redirects
back to the one existing, already-verified `/callback` route to actually complete the flow. No new
OAuth infrastructure was built.

## Disconnect

The one genuinely new capability this task required: `IGoogleCalendarTokenRepository` gained
`delete_by_user_id(user_id) -> None` (plus its `SqlAlchemyGoogleCalendarTokenRepository`
implementation) — the repository interface's only missing CRUD operation, the same kind of
minimal, necessary extension as `list_by_study_plan_id` was for the Planner-Calendar integration.
The route checks existence first and 404s if nothing is connected, matching
`DELETE /documents/{id}`'s idempotent-404 convention (see
[knowledge-base-api.md](knowledge-base-api.md#delete-document)) rather than a silent no-op `204`.
This is a **local disconnect only** — it does not call Google's own revoke endpoint, an
unchanged known gap from [google-calendar-auth.md](google-calendar-auth.md#known-gaps--next-steps).

## Sync Plan

`POST /calendar/sync/plan/{plan_id}` calls `PlannerCalendarSyncService.approve_and_sync(plan_id)`
exactly as built — this endpoint **is** the "wire the route to the sync service instead of
`ApprovalService.approve()` directly" step both
[planner-agent.md](planner-agent.md#known-gaps--next-steps) and
[planner-calendar-integration.md](planner-calendar-integration.md#known-gaps--next-steps) called
out as deferred. `POST /api/v1/plans/{plan_id}/approve` itself is untouched and still calls
`ApprovalService.approve()` alone (no calendar side effect) — a caller chooses which behavior it
wants by which endpoint it calls.

Response is `SyncPlanResponse{plan, created_events, failed_task_count}` — a flat mirror of
`PlanCalendarSyncResult`, reusing the existing `StudyPlanResponse` ([plans.py](plans.py)) and
`CalendarEvent` ([calendar-event-schemas.md](calendar-event-schemas.md)) schemas as-is.
Deliberately **not** `StudyTaskEvent`: pairing each created event back to the specific task it
came from is unsafe to do generically once some tasks have failed (`created_events` only contains
successes, so a positional zip against every task would misalign) — reconstructing that pairing
correctly is real logic this task's "no business logic" instruction rules out, so a flat,
honestly-labeled list is what's returned instead.

Error mapping: `PlanNotFoundError` → `404`; `InvalidPlanTransitionError` → `409` (e.g. the plan is
already `active`); `GoogleCalendarNotConnectedError` → `404` ("no Google Calendar connection to
sync to" — distinct from the OAuth callback's own `400` mapping for a different sub-case,
malformed exchange data rather than a missing connection).

## Sync Recall

`POST /calendar/sync/recall` calls `RecallCalendarSyncService.generate_and_sync(user_id,
topic_id)` exactly as built. The request body reuses `GenerateRecallRequest` unmodified — the
exact schema `POST /recall/generate` already takes ([recall-api.md](recall-api.md)) — since this
endpoint wraps the same underlying operation, just with a calendar side effect added.

Response is `RevisionEvent{topic_id, next_revision, event}` — here, unlike Sync Plan, pairing is
completely safe: `generate_and_sync` produces exactly **one** event per call for the **one**
topic named in the request, so `topic_id` (the input), `next_revision` (from
`result.recall_result.schedule`), and `event` (from `result.calendar_event`) combine with zero
ambiguity, zero decision-making — pure field mapping. This is the one place in this task where a
schema from [calendar-event-schemas.md](calendar-event-schemas.md) (`RevisionEvent`) gets wired
in for real, closing that file's "no route assembles this shape yet" gap for the single-event
case while leaving `StudyTaskEvent` still unwired for the batch case (see above).

Error mapping: `InsufficientRecallHistoryError` → `404` (same mapping as `POST /recall/generate`);
`GoogleCalendarNotConnectedError` → `404`.

## Layers

| Layer | Path |
|---|---|
| Routes | `backend/api/v1/routes/calendar.py` |
| Schemas | `backend/api/v1/schemas/calendar.py` (`SyncPlanResponse`) — reuses `AuthorizationUrlResponse`/`GoogleCalendarStatusResponse` from `schemas/google_calendar.py`, `CalendarEvent`/`RevisionEvent` from `schemas/calendar_events.py`, `StudyPlanResponse` from `schemas/plans.py`, `GenerateRecallRequest` from `schemas/recall.py` |
| Dependencies | `backend/api/v1/dependencies/calendar.py` — `get_google_calendar_service`, `get_planner_calendar_sync_service`, `get_recall_calendar_sync_service`; reuses `get_google_calendar_auth_service`/`get_google_calendar_token_repository` from `dependencies/google_calendar.py` unchanged |
| New repository method | `IGoogleCalendarTokenRepository.delete_by_user_id` / `SqlAlchemyGoogleCalendarTokenRepository` |

Every composition function in `dependencies/calendar.py` builds its collaborators exactly the way
the pre-existing `get_approval_service` (`dependencies/plans.py`) and `get_recall_pipeline`
(`dependencies/recall.py`) already do — no new service was written to support this API layer,
only new *composition* of already-built pieces, per "reuse services only."

## No ownership check on Sync Plan, inherited not introduced

`PlannerCalendarSyncService.approve_and_sync()` takes only a `plan_id`, exactly like
`ApprovalService.approve()` itself — neither checks that the plan belongs to the caller. This is
the same pre-existing, already-documented gap in
[planner-agent.md](planner-agent.md#known-gaps--next-steps) ("No ownership check on read/lifecycle
endpoints"); this task reuses that service as-is rather than adding new authorization logic, which
"no business logic" rules out introducing here.

## Verified behavior

Driven end-to-end through the real app (`httpx.AsyncClient` on ASGI transport, real JWT
register/login) against the **live Postgres container**, with only the Calendar API transport
(used by Sync Plan/Sync Recall) replaced by a stub — no real Google credentials exist in this
environment, the same posture as every other Google Calendar verification this session. Connect
and Disconnect needed **no override at all**: Connect only builds a URL and signs a state token
(no network call), and Disconnect only touches the token repository directly.

- All four endpoints returned `403` without a token.
- `DELETE /disconnect` before ever connecting returned `404`.
- `POST /connect` returned a genuine Google consent URL (`access_type=offline&prompt=consent`).
- A connection was seeded directly via the repository (the OAuth callback itself is already
  verified end-to-end in [google-calendar-auth.md](google-calendar-auth.md)).
- `POST /sync/recall` with no revision history returned `404`; after seeding one revision, it
  returned `200` with a `RevisionEvent` carrying the right `topic_id` and a Google-shaped event id.
- A second `/sync/recall` call (after a better revision) left exactly **one**
  `recall_calendar_events` row — confirmed by SQL — proving update-in-place through the API layer,
  not just at the service layer.
- A real draft plan (created via the existing `POST /plans`) was synced via
  `POST /sync/plan/{id}`: the response's plan was `active`, with exactly 10 `created_events` and
  `failed_task_count == 0` for a 10-day/2-subject plan.
- Re-syncing the now-active plan returned `409`; an unknown plan id returned `404`.
- `DELETE /disconnect` returned `204`, and a subsequent `/sync/recall` call correctly returned
  `404` (no longer connected).

Cleanup cascade-deleted the seeded user and every plan/recall/calendar-mapping row.

## Known gaps / next steps

- Disconnect is local-only — it does not call Google's OAuth revoke endpoint, unchanged from
  [google-calendar-auth.md](google-calendar-auth.md#known-gaps--next-steps).
- No ownership check on Sync Plan (see above) — inherited from `ApprovalService`/
  [planner-agent.md](planner-agent.md), not introduced here.
- `StudyTaskEvent` (see [calendar-event-schemas.md](calendar-event-schemas.md)) is still unwired —
  Sync Plan's response uses a flat `CalendarEvent` list rather than pairing each event back to its
  source task, since that pairing isn't safely reconstructable once any task has failed without
  changing `PlannerCalendarSyncService`'s own return shape (out of scope: "reuse services only").
- `POST /api/v1/plans/{plan_id}/approve` and `POST /api/v1/recall/generate` /
  `POST /api/v1/recall/revisions` remain unchanged and calendar-unaware; a client must call the
  Calendar API's own endpoints to get the calendar side effect, matching this task's scope
  (building a new surface, not modifying the existing Plans/Recall routes).
