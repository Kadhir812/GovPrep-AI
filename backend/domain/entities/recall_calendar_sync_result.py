from dataclasses import dataclass

from domain.entities.calendar_event import CalendarEvent
from domain.entities.recall_pipeline_result import RecallPipelineResult


@dataclass(frozen=True, slots=True)
class RecallCalendarSyncResult:
    """RecallCalendarSyncService.generate_and_sync()'s output: the recall
    pipeline's own result (recommendation + saved schedule - unchanged,
    since this integration never recalculates anything) alongside what
    happened on the calendar side. `created` is True the first time a
    (user, topic) gets a calendar event, and also True if a previously
    linked event had been deleted on Google's side and had to be recreated
    (see recall-calendar-integration.md) - False means an existing event's
    date was moved in place."""

    recall_result: RecallPipelineResult
    calendar_event: CalendarEvent
    created: bool
