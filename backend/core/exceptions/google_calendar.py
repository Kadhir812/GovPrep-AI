class GoogleOAuthError(Exception):
    """Raised when Google's token endpoint rejects a code exchange or a
    refresh-token request (invalid_grant, invalid_client, network failure,
    non-2xx response, ...)."""


class GoogleCalendarNotConnectedError(Exception):
    """Raised when a valid access token is requested for a user who has
    never completed the OAuth2 flow - there is no stored refresh token to
    obtain one from."""


class GoogleCalendarTokenNotFoundError(Exception):
    """Raised when an update targets a google_calendar_tokens id that
    doesn't exist."""


class InvalidOAuthStateError(Exception):
    """Raised when the callback's `state` parameter doesn't verify - expired,
    forged, or issued for a different purpose. Prevents the callback from
    trusting an unauthenticated Google redirect to assert whose account is
    being connected."""


class GoogleCalendarApiError(Exception):
    """Raised when the Calendar API v3 itself rejects a request (bad event
    body, insufficient scope, rate limit, network failure, any non-2xx
    response other than the 404 case below)."""


class CalendarEventNotFoundError(Exception):
    """Raised when Update/Delete Event targets an event id Google's Calendar
    API returns 404 for - already deleted, never existed, or belongs to a
    different calendar."""
