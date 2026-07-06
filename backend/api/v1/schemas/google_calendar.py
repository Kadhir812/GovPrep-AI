from datetime import datetime

from pydantic import BaseModel


class AuthorizationUrlResponse(BaseModel):
    """GET /integrations/google-calendar/authorize response - the URL a
    client redirects the user's browser to, to reach Google's consent
    screen."""

    authorization_url: str


class GoogleCalendarStatusResponse(BaseModel):
    """GET /integrations/google-calendar/callback and .../status response.
    `expires_at` is the *current* stored access token's expiry, not
    necessarily still valid by the time a caller reads it - callers wanting
    a token guaranteed fresh must go through get_valid_access_token()
    in-process (see google-calendar-auth.md), which this response
    deliberately never exposes."""

    connected: bool
    scope: str | None = None
    expires_at: datetime | None = None
