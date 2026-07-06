import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class RecallCalendarEventRecord:
    """The Recall-Calendar integration's own bookkeeping: which Google
    Calendar event id represents one (user, topic)'s revision reminder -
    the domain shape of a `recall_calendar_events` row. Belongs to neither
    the Recall Agent's schema (recall-database.md) nor
    GoogleCalendarService (google-calendar-events.md); it exists solely so
    RecallCalendarSyncService can tell "create" from "update" across
    repeated syncs, the same reasoning IGoogleCalendarTokenRepository's
    table lives on its own rather than bolted onto `users`."""

    id: uuid.UUID
    user_id: uuid.UUID
    topic_id: str
    calendar_event_id: str
    created_at: datetime
    updated_at: datetime
