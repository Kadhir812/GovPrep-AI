from datetime import datetime
from typing import Any

import httpx

from core.exceptions.google_calendar import CalendarEventNotFoundError, GoogleCalendarApiError
from domain.entities.calendar_event import CalendarEvent

_CALENDAR_API_BASE = "https://www.googleapis.com/calendar/v3"


def _to_google_body(event: CalendarEvent) -> dict[str, Any]:
    body: dict[str, Any] = {
        "summary": event.summary,
        "start": {"dateTime": event.start.isoformat(), "timeZone": event.timezone},
        "end": {"dateTime": event.end.isoformat(), "timeZone": event.timezone},
    }
    if event.description is not None:
        body["description"] = event.description
    if event.location is not None:
        body["location"] = event.location
    return body


def _from_google_body(body: dict[str, Any]) -> CalendarEvent:
    return CalendarEvent(
        id=body.get("id"),
        summary=body.get("summary", ""),
        description=body.get("description"),
        location=body.get("location"),
        start=datetime.fromisoformat(body["start"]["dateTime"]),
        end=datetime.fromisoformat(body["end"]["dateTime"]),
        timezone=body["start"].get("timeZone", "UTC"),
        html_link=body.get("htmlLink"),
    )


class GoogleCalendarClient:
    """The Calendar API v3 protocol only - HTTP calls against Google's REST
    API, given a caller-supplied access token per call. No OAuth, no token
    storage, no refresh, no knowledge of a user id: an access token is a
    required argument on every method, obtained by the caller from
    GoogleCalendarAuthService.get_valid_access_token() (see
    google-calendar-auth.md) - this class never sees a refresh token or a
    stored credential at all, the same dependency-free posture
    GoogleOAuthClient has relative to persistence.

    An httpx.AsyncClient instance can be injected via the `client=`
    constructor parameter, bypassing real network access entirely - the
    same testing seam GoogleOAuthClient and OpenAIEmbeddingService offer."""

    def __init__(self, client: httpx.AsyncClient | None = None, timeout: float = 30.0) -> None:
        self._client = client or httpx.AsyncClient(timeout=timeout)

    async def create_event(self, access_token: str, calendar_id: str, event: CalendarEvent) -> CalendarEvent:
        body = await self._request(
            "POST", f"/calendars/{calendar_id}/events", access_token, json=_to_google_body(event)
        )
        return _from_google_body(body)

    async def update_event(
        self, access_token: str, calendar_id: str, event_id: str, event: CalendarEvent
    ) -> CalendarEvent:
        """A full replace (`events.update`, PUT), not a partial patch -
        CalendarEvent always carries every field the create path requires,
        so there is no "only the changed fields" input to send a smaller
        PATCH body from; one request shape for both stages."""
        body = await self._request(
            "PUT", f"/calendars/{calendar_id}/events/{event_id}", access_token, json=_to_google_body(event)
        )
        return _from_google_body(body)

    async def delete_event(self, access_token: str, calendar_id: str, event_id: str) -> None:
        await self._request(
            "DELETE", f"/calendars/{calendar_id}/events/{event_id}", access_token, expect_body=False
        )

    async def list_events(
        self,
        access_token: str,
        calendar_id: str,
        time_min: datetime | None = None,
        time_max: datetime | None = None,
    ) -> list[CalendarEvent]:
        """singleEvents=true + orderBy=startTime: recurring events are
        expanded to individual instances and results come back in
        chronological order - the shape a "Get Events" caller actually
        wants, not Google's default (recurring series collapsed, unordered)."""
        params: dict[str, str] = {"singleEvents": "true", "orderBy": "startTime"}
        if time_min is not None:
            params["timeMin"] = time_min.isoformat()
        if time_max is not None:
            params["timeMax"] = time_max.isoformat()

        body = await self._request("GET", f"/calendars/{calendar_id}/events", access_token, params=params)
        return [_from_google_body(item) for item in body.get("items", [])]

    async def _request(
        self,
        method: str,
        path: str,
        access_token: str,
        json: dict[str, Any] | None = None,
        params: dict[str, str] | None = None,
        expect_body: bool = True,
    ) -> dict[str, Any]:
        try:
            response = await self._client.request(
                method,
                f"{_CALENDAR_API_BASE}{path}",
                headers={"Authorization": f"Bearer {access_token}"},
                json=json,
                params=params,
            )
        except httpx.HTTPError as exc:
            raise GoogleCalendarApiError(f"Request to Google Calendar API failed: {exc}") from exc

        if response.status_code == 404:
            raise CalendarEventNotFoundError(f"Calendar event not found: {path}")
        if response.status_code >= 400:
            raise GoogleCalendarApiError(
                f"Google Calendar API returned {response.status_code}: {response.text}"
            )

        return response.json() if expect_body else {}
