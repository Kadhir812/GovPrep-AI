import uuid
from datetime import datetime
from typing import Literal, NotRequired, TypedDict

from domain.entities.calendar_event import CalendarEvent


class CalendarAgentState(TypedDict):
    """State shape for the Calendar node's future graph, same posture as
    TestAgentState (agents/testmc/models/state.py): a plain TypedDict, no
    langgraph import, with an `action` discriminator because
    GoogleCalendarService (mcp/google_calendar/calendar_service.py) exposes
    four operations (create/update/delete/get), not one.

    Inputs are exactly GoogleCalendarService's own parameters, unwrapped
    onto the state per action - no normalization, no defaults invented
    here. Sync-level concerns (Planner/Recall pairing, event-id bookkeeping)
    stay in PlannerCalendarSyncService/RecallCalendarSyncService
    (agents/orchestrator/) - deliberately outside this node."""

    action: Literal["create_event", "update_event", "delete_event", "get_events"]

    # every action
    user_id: uuid.UUID

    # "create_event" / "update_event" inputs
    event: NotRequired[CalendarEvent | None]

    # "update_event" / "delete_event" inputs
    event_id: NotRequired[str | None]

    # "get_events" inputs
    time_min: NotRequired[datetime | None]
    time_max: NotRequired[datetime | None]

    # outputs, filled in by CalendarAgentNode depending on which action ran
    calendar_event: NotRequired[CalendarEvent | None]
    calendar_events: NotRequired[list[CalendarEvent]]
