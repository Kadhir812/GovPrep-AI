from datetime import date, datetime

from pydantic import BaseModel, Field


class CalendarEvent(BaseModel):
    """Mirrors domain.entities.calendar_event.CalendarEvent - one Google
    Calendar event, timed only (see google-calendar-events.md). `id` /
    `html_link` are Google-assigned, absent (`None`) on a caller-built event
    before creation; a caller never sets `id` to choose an event's
    identity. Field constraints are data-validity bounds, not business
    rules - a blank summary or timezone label is malformed, not a policy
    call."""

    id: str | None = None
    summary: str = Field(min_length=1)
    description: str | None = None
    location: str | None = None
    start: datetime
    end: datetime
    timezone: str = Field(default="UTC", min_length=1)
    html_link: str | None = None

    model_config = {"from_attributes": True}


class StudyTaskEvent(BaseModel):
    """One Planner study task's calendar event - pairs the source task's
    context (`plan_date`/`day_type`/`subject`/`hours`, the shape of one
    item inside a `daily_plans` row's `tasks` JSONB, see
    planner-calendar-integration.md) with the `CalendarEvent`
    `PlannerCalendarSyncService` created for it. `day_type` mirrors the
    string constants in `domain.entities.study_schedule`
    (`study`/`revision`/`mock_test`); `subject` is `None` for revision and
    mock-test days, matching `PlannedDay.subject`. Schema only - no route
    or service assembles or reads this shape yet."""

    plan_date: date
    day_type: str = Field(min_length=1)
    subject: str | None = None
    hours: float = Field(ge=0.0)
    event: CalendarEvent

    model_config = {"from_attributes": True}


class RevisionEvent(BaseModel):
    """One recall topic's revision calendar event - pairs the topic and its
    next revision date (see recall-calendar-integration.md) with the
    `CalendarEvent` `RecallCalendarSyncService` created or updated for it.
    `topic_id` carries the same opaque topic-label vocabulary as every
    other recall/progress table (see recall-database.md). Schema only - no
    route or service assembles or reads this shape yet."""

    topic_id: str = Field(min_length=1, max_length=255)
    next_revision: date
    event: CalendarEvent

    model_config = {"from_attributes": True}
