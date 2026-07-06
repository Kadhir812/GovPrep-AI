from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class CalendarEvent:
    """One Google Calendar event - the shape crossing the Calendar API v3
    boundary both directions: what a caller supplies to create/update, and
    what Google returns. `id`/`html_link` are Google-assigned, `None` on a
    caller-built event before creation; a caller never sets `id` to choose
    an event's identity (Google does).

    Scope: timed events only (Google's `dateTime` + `timeZone` start/end
    shape) - all-day events (`date`-only, no `dateTime`) aren't produced or
    accepted here, a documented gap rather than built speculatively."""

    summary: str
    start: datetime
    end: datetime
    description: str | None = None
    location: str | None = None
    timezone: str = "UTC"
    id: str | None = None
    html_link: str | None = None
