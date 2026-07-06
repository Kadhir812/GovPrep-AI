import uuid
from datetime import datetime

from domain.entities.calendar_event import CalendarEvent
from mcp.google_calendar.calendar_client import GoogleCalendarClient
from mcp.google_calendar.google_calendar_auth_service import GoogleCalendarAuthService


class GoogleCalendarService:
    """Create/Update/Delete/Get Google Calendar events for one user.
    Reuses OAuth: every method calls
    GoogleCalendarAuthService.get_valid_access_token(user_id) (see
    google-calendar-auth.md) to obtain a guaranteed-fresh access token
    before calling the Calendar API - this class never touches
    IGoogleCalendarTokenRepository, the token encryption utility, or
    GoogleOAuthClient directly, and never stores a token itself. If the
    user hasn't connected Google Calendar, GoogleCalendarNotConnectedError
    propagates unchanged from get_valid_access_token - no business logic
    wraps it here.

    No Planner integration, by construction: this class has no dependency
    on PlannerService/ApprovalService or anything under agents/planner/,
    and nothing there depends on this class either."""

    def __init__(
        self,
        auth_service: GoogleCalendarAuthService,
        calendar_client: GoogleCalendarClient,
        calendar_id: str = "primary",
    ) -> None:
        self._auth_service = auth_service
        self._calendar_client = calendar_client
        self._calendar_id = calendar_id

    async def create_event(self, user_id: uuid.UUID, event: CalendarEvent) -> CalendarEvent:
        access_token = await self._auth_service.get_valid_access_token(user_id)
        return await self._calendar_client.create_event(access_token, self._calendar_id, event)

    async def update_event(self, user_id: uuid.UUID, event_id: str, event: CalendarEvent) -> CalendarEvent:
        access_token = await self._auth_service.get_valid_access_token(user_id)
        return await self._calendar_client.update_event(access_token, self._calendar_id, event_id, event)

    async def delete_event(self, user_id: uuid.UUID, event_id: str) -> None:
        access_token = await self._auth_service.get_valid_access_token(user_id)
        await self._calendar_client.delete_event(access_token, self._calendar_id, event_id)

    async def get_events(
        self,
        user_id: uuid.UUID,
        time_min: datetime | None = None,
        time_max: datetime | None = None,
    ) -> list[CalendarEvent]:
        access_token = await self._auth_service.get_valid_access_token(user_id)
        return await self._calendar_client.list_events(access_token, self._calendar_id, time_min, time_max)
