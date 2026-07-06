import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class GoogleCalendarToken:
    """One user's linked Google account - the domain shape of a
    `google_calendar_tokens` row (see google-calendar-auth.md). Unlike this
    app's own RefreshToken (which stores only a jti, never the JWT itself),
    `access_token`/`refresh_token` here ARE the actual Google-issued secrets,
    because a future calendar-reading stage needs them back to call Google's
    API - the repository encrypts them at rest and decrypts them back into
    this plaintext-in-memory shape on read, the same way ORM<->domain
    mapping already happens at the repository boundary."""

    id: uuid.UUID
    user_id: uuid.UUID
    access_token: str
    refresh_token: str
    expires_at: datetime
    scope: str
    created_at: datetime
    updated_at: datetime
