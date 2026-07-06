from dataclasses import dataclass

from domain.entities.calendar_event import CalendarEvent
from domain.entities.study_plan import StudyPlan


@dataclass(frozen=True, slots=True)
class PlanCalendarSyncResult:
    """PlannerCalendarSyncService.approve_and_sync()/sync_events()'s
    output: the now-active plan alongside what actually happened on the
    calendar side. `created_events` holds one entry per task that synced
    successfully - a mix of newly created and in-place-updated events on
    a repeat sync (see PlannerCalendarSyncService.sync_events's
    create-or-update behavior); the name is kept for API compatibility
    rather than renamed to something like `synced_events`.
    `failed_task_count` is honest, not fabricated - Google-side failures on
    individual tasks (see google-calendar-events.md's GoogleCalendarApiError)
    don't undo the approval (already committed) and don't abort the
    remaining tasks; they're counted, the same truthful-count policy as
    `tests.total_questions` under-recording a partially malformed
    generation."""

    plan: StudyPlan
    created_events: tuple[CalendarEvent, ...]
    failed_task_count: int
