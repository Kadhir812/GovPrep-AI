# Google Calendar — Events

Create/Update/Delete/Get events on a user's Google Calendar, reusing the OAuth stage
([google-calendar-auth.md](google-calendar-auth.md)) for every call rather than touching stored
tokens, encryption, or the OAuth2 protocol directly. This is the "reading/writing events" stage
that doc's known gaps explicitly deferred. **No Planner integration** — nothing here is called
by `PlannerService`/`ApprovalService`, and nothing here imports anything under `agents/planner/`
(confirmed by grep in both directions), per scope.

## Workflow

```
create_event(user_id, event)   }
update_event(user_id, id, event) }   get_valid_access_token(user_id)   (reused OAuth,
delete_event(user_id, id)        }        -> access_token                see google-calendar-auth.md)
get_events(user_id, time_min?, time_max?) }
                                       -> GoogleCalendarClient.{create,update,delete,list}_event(s)
                                       -> Calendar API v3 (https://www.googleapis.com/calendar/v3)
```

Every method is the same two-step shape: obtain a guaranteed-fresh access token via
`GoogleCalendarAuthService.get_valid_access_token(user_id)`, then make exactly one Calendar API
v3 call with it. If the user hasn't connected Google Calendar,
`GoogleCalendarNotConnectedError` propagates unchanged — no Calendar API call is even attempted.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/calendar_event.py` | `CalendarEvent` — the shape crossing the Calendar API v3 boundary both directions |
| Protocol client | `backend/mcp/google_calendar/calendar_client.py` | `GoogleCalendarClient` — HTTP calls against Calendar API v3, given an access token per call. No OAuth, no storage, no user id |
| Service | `backend/mcp/google_calendar/calendar_service.py` | `GoogleCalendarService` — Create/Update/Delete/Get, reusing OAuth |
| Exceptions | `backend/core/exceptions/google_calendar.py` | `GoogleCalendarApiError`, `CalendarEventNotFoundError` (added to the existing OAuth exceptions) |
| Node | `backend/agents/calendar/node.py` + `backend/agents/calendar/models/state.py` | `CalendarAgentNode`/`CalendarAgentState` — graph-ready node wrapping `GoogleCalendarService`, no graph |

No domain interface: like `GoogleOAuthClient`/`GoogleCalendarAuthService`, this is a
provider-specific integration with one external system, not a swappable strategy the rest of the
app would choose between multiple implementations of — the same "no interface" precedent as
`RecallIntervalCalculator`/`StudyPlanGenerator`, just for a different reason (single-provider
integration rather than deterministic algorithm).

## Usage

```python
from mcp.google_calendar.calendar_client import GoogleCalendarClient
from mcp.google_calendar.calendar_service import GoogleCalendarService
from domain.entities.calendar_event import CalendarEvent

service = GoogleCalendarService(
    auth_service=google_calendar_auth_service,   # see google-calendar-auth.md
    calendar_client=GoogleCalendarClient(),
    calendar_id="primary",                        # default: the user's own primary calendar
)

created = await service.create_event(user_id, CalendarEvent(
    summary="Revise 8.1 Liberalism", start=start_dt, end=end_dt, timezone="Asia/Kolkata",
))
created.id            # Google-assigned event id
created.html_link     # Google Calendar's own event URL

updated = await service.update_event(user_id, created.id, CalendarEvent(
    summary="Revise 8.1 Liberalism (moved)", start=new_start, end=new_end, timezone="Asia/Kolkata",
))

await service.delete_event(user_id, created.id)

events = await service.get_events(user_id, time_min=start_of_week, time_max=end_of_week)
```

## Design decisions

- **`update_event` is a full replace (`events.update`, HTTP `PUT`), not a partial patch** —
  `CalendarEvent` always carries every field the create path requires, so there's no
  "only-the-changed-fields" shape to send a smaller `PATCH` body from; one request shape serves
  both stages.
- **`get_events` always sends `singleEvents=true&orderBy=startTime`** — Google's default returns
  recurring series collapsed and unordered; a caller asking "what's on my calendar between X and
  Y" wants expanded, chronological instances, not a decision to make per call.
- **Timed events only** — `CalendarEvent` always sends `dateTime`+`timeZone`; Google's
  all-day-event shape (`date` only, no time) is neither produced nor accepted. A documented gap,
  not built speculatively for a scope no task asked for.
- **`calendar_id` defaults to `"primary"`** — the user's own primary calendar, the only
  meaningful default without any calendar-selection UI; a constructor parameter, not hardcoded.
- **No business logic beyond the two-step delegate** — each of the four methods is exactly
  "get a token, make one API call"; no retry, no validation, no caching. Reuse means reuse: the
  service never re-implements anything `GoogleCalendarAuthService` or `GoogleOAuthClient`
  already does.

## Error mapping

| Situation | Exception |
|---|---|
| User hasn't connected Google Calendar | `GoogleCalendarNotConnectedError` (from the reused OAuth stage, propagates unchanged) |
| Google returns `404` for an event id (Update/Delete) | `CalendarEventNotFoundError` |
| Any other non-2xx from Calendar API v3, or a network failure | `GoogleCalendarApiError` |

## Verified behavior

**Body round-trip**: a `CalendarEvent` built with description/location/a non-UTC timezone
serializes to Google's `{summary, start: {dateTime, timeZone}, end: {...}, description,
location}` shape with no `id` sent (Google assigns it); parsing a Google-shaped response back
(with `id`/`htmlLink` added) reproduces the original fields plus those two.

**`GoogleCalendarClient`** against a mocked `httpx` transport (no real Google credentials exist
in this environment, matching the OAuth stage's own verification posture): create/update/delete/
list each hit the correct HTTP method and `/calendars/{id}/events[...]` path with
`Authorization: Bearer <token>`; `list_events` sent `singleEvents=true`, `orderBy=startTime`, and
the given `timeMin`/`timeMax`; a `404` response raised `CalendarEventNotFoundError`; a `403`
response raised `GoogleCalendarApiError`.

**`GoogleCalendarService`** — constructed over the *real* `GoogleCalendarAuthService` (a fake
token repository plus a stub standing in for Google's OAuth token endpoint, same shape as
[google-calendar-auth.md](google-calendar-auth.md)'s own verification) and a
`GoogleCalendarClient` with a mocked Calendar API transport: a never-connected user raised
`GoogleCalendarNotConnectedError` with the Calendar API mock recording **zero** calls (proving
the OAuth check happens before any event call is attempted); once connected, all four methods
(`create_event`/`update_event`/`delete_event`/`get_events`) called the Calendar API with the
exact stored access token and the correct HTTP verbs (`POST`/`PUT`/`DELETE`/`GET`); with the
stored token forced expired, `get_events` transparently triggered exactly one refresh and then
called the Calendar API with the **newly refreshed** access token, not the stale one — proving
"reuse OAuth" means every call gets a token verified fresh by the auth stage, never a token this
service reads or caches itself.

## LangGraph node

`CalendarAgentNode` (`agents/calendar/node.py`) is the node only — no graph, no `langgraph`
import, same posture as `PlannerAgentNode`/`RecallAgentNode`/`TestAgentNode`:

- `CalendarAgentState` (`agents/calendar/models/state.py`) is a plain `TypedDict` with an
  `action` discriminator (`"create_event"`/`"update_event"`/`"delete_event"`/`"get_events"`) —
  unlike `RecallAgentState`/`PlannerAgentState`, `GoogleCalendarService` exposes four operations,
  not one, so the node needs the same "dispatch by discriminator" shape `TestAgentState` uses.
  Inputs are exactly `GoogleCalendarService`'s own parameters (`user_id` always; `event` for
  create/update; `event_id` for update/delete; `time_min`/`time_max`, both `NotRequired`, for
  get); outputs are `calendar_event` (create/update) or `calendar_events` (get).
- `CalendarAgentNode.__call__(state) -> dict` reads `action` and forwards straight to the
  matching `GoogleCalendarService` method, returning the partial state update
  (`{"calendar_event": ...}`, `{"calendar_events": ...}`, or `{}` for `delete_event`, which has no
  result to carry). No business logic — no event validation, no OAuth handling, no retry
  decisions; `GoogleCalendarNotConnectedError`/`CalendarEventNotFoundError`/
  `GoogleCalendarApiError` all propagate unchanged, same as every other node in this codebase. An
  unrecognized `action` raises `ValueError`, matching `TestAgentNode`.
- Sync-level concerns — pairing events back to Planner tasks, upserting
  `recall_calendar_events` rows — stay in `PlannerCalendarSyncService`/`RecallCalendarSyncService`
  (see [planner-calendar-integration.md](planner-calendar-integration.md) and
  [recall-calendar-integration.md](recall-calendar-integration.md)), deliberately outside this
  node; those services still compose `GoogleCalendarService` directly and are unchanged by the
  node's existence.

Verified with a fake, duck-typed stand-in for `GoogleCalendarService` (no OAuth/client involved,
isolating the node's own dispatch logic): each of the four actions called exactly the matching
method with exactly the state's fields and returned exactly the one expected key
(`delete_event` returned `{}`); an unrecognized action raised `ValueError` before any service
method was called.

## Known gaps / next steps

- No API route for the node or the raw service — `CalendarAgentNode` is a library-level
  dispatcher only, consistent with how `StudyTrackingService`/`RecallService` shipped before
  their own API stages arrived; a future endpoint task would wire it the same way
  `get_progress_pipeline` was wired for the Progress API.
- No actual graph yet — `langgraph` is still not a dependency anywhere; `CalendarAgentNode` is
  left graph-ready (state in, updated-keys-only dict out) but nothing calls it today except the
  verification above.
- All-day events aren't supported (see "Design decisions" above) — only timed
  (`dateTime`+`timeZone`) events.
- `update_event` always sends a full replacement body — there's no partial-field-update entry
  point (e.g. "just change the location").
- No recurrence — `CalendarEvent` has no `recurrence` field; every created event is a single,
  non-repeating event (or an already-expanded instance from `get_events`).
- No pagination on `get_events` — Google's `nextPageToken` isn't followed; a very large result
  set (beyond a page) would be silently truncated to Google's default page size.
- Planner integration now exists — `PlannerCalendarSyncService` (see
  [planner-calendar-integration.md](planner-calendar-integration.md)) creates one event per study
  task after plan approval. It composes this service and `ApprovalService` from the outside;
  neither this file's `GoogleCalendarService` nor `ApprovalService` itself gained any awareness
  of the other.
- Recall integration now exists too — `RecallCalendarSyncService` (see
  [recall-calendar-integration.md](recall-calendar-integration.md)) creates or updates one
  revision event per recall schedule generation, using both `create_event` and `update_event`
  (the Planner integration only ever uses `create_event`). Same posture: `GoogleCalendarService`
  gained no awareness of Recall.
- Real Google OAuth credentials still aren't configured in this environment (unchanged from
  [google-calendar-auth.md](google-calendar-auth.md)), so the actual live Calendar API calls are
  unverified here — everything provable without them was verified against a mocked transport.
