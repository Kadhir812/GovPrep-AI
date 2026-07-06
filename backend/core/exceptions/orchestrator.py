class RecallCalendarEventNotFoundError(Exception):
    """Raised when an update targets a recall_calendar_events id that
    doesn't exist."""


class PlannerCalendarEventNotFoundError(Exception):
    """Raised when an update targets a planner_calendar_events id that
    doesn't exist."""
