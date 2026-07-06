from agents.calendar.models.state import CalendarAgentState
from mcp.google_calendar.calendar_service import GoogleCalendarService


class CalendarAgentNode:
    """LangGraph-shaped node for the Calendar Agent: receives a request
    already placed on the state (`action` plus whichever fields it needs),
    calls the already-built GoogleCalendarService
    (mcp/google_calendar/calendar_service.py) - never touches
    GoogleCalendarAuthService, GoogleCalendarClient, or the token
    repository directly - and returns the response as a partial state
    update, the standard LangGraph node contract (state in,
    updated-keys-only dict out, merged back onto the state by whatever
    graph eventually calls this).

    No business logic of its own: no event validation, no OAuth/token
    handling, no retry or error-recovery decisions happen here - only
    reading the requested action and forwarding to whichever
    GoogleCalendarService method it maps to, the same
    "dispatch by discriminator, not decide anything" shape as
    TestAgentNode (agents/testmc/node.py). GoogleCalendarNotConnectedError,
    CalendarEventNotFoundError, and GoogleCalendarApiError all propagate
    unchanged; how to surface them is the caller's concern, same as every
    other node in this codebase.

    No graph either: no `langgraph` import (not a dependency of this
    project yet), no StateGraph/edges/compilation - this is the node
    function only, left ready to be added to a graph later without
    changes, the same posture as PlannerAgentNode, TestAgentNode,
    RecallAgentNode, and ProgressAgentNode."""

    def __init__(self, calendar_service: GoogleCalendarService) -> None:
        self._calendar_service = calendar_service

    async def __call__(self, state: CalendarAgentState) -> dict:
        action = state["action"]

        if action == "create_event":
            calendar_event = await self._calendar_service.create_event(
                user_id=state["user_id"],
                event=state["event"],
            )
            return {"calendar_event": calendar_event}

        if action == "update_event":
            calendar_event = await self._calendar_service.update_event(
                user_id=state["user_id"],
                event_id=state["event_id"],
                event=state["event"],
            )
            return {"calendar_event": calendar_event}

        if action == "delete_event":
            await self._calendar_service.delete_event(
                user_id=state["user_id"],
                event_id=state["event_id"],
            )
            return {}

        if action == "get_events":
            calendar_events = await self._calendar_service.get_events(
                user_id=state["user_id"],
                time_min=state.get("time_min"),
                time_max=state.get("time_max"),
            )
            return {"calendar_events": calendar_events}

        raise ValueError(f"Unsupported action: {action!r}")
