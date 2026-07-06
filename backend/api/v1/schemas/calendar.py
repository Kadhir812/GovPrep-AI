from pydantic import BaseModel

from api.v1.schemas.calendar_events import CalendarEvent
from api.v1.schemas.plans import StudyPlanResponse


class SyncPlanResponse(BaseModel):
    """POST /calendar/sync/plan/{plan_id} response - mirrors
    PlanCalendarSyncResult (see planner-calendar-integration.md) exactly:
    the now-active plan, every event actually created, and an honest count
    of any that failed. Reuses StudyPlanResponse and CalendarEvent as-is -
    no new field-level schema, just a composite of two already-existing
    ones. Deliberately NOT StudyTaskEvent (see calendar-event-schemas.md):
    pairing each created event back to the specific task it came from is
    unsafe to do generically once some tasks have failed (the index
    alignment between `daily_plans` tasks and `created_events` breaks), so
    that reconstruction is left undone rather than risking a wrong
    pairing - a flat list of what was actually created is the honest
    result."""

    plan: StudyPlanResponse
    created_events: list[CalendarEvent]
    failed_task_count: int

    model_config = {"from_attributes": True}
