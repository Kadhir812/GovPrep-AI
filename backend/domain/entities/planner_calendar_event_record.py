import uuid
from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True, slots=True)
class PlannerCalendarEventRecord:
    """The Planner-Calendar integration's own bookkeeping: which Google
    Calendar event id represents one study task's reminder - the domain
    shape of a `planner_calendar_events` row. Keyed by `(daily_plan_id,
    task_index)` rather than a topic string (Recall's key) because a
    study task has no identity of its own beyond its position inside a
    `daily_plans.tasks` JSONB list. `study_plan_id` and `user_id` are
    stored directly (denormalized, same reasoning
    `RecallCalendarEventRecord` stores `user_id` directly) so a caller can
    look up or delete every event for a plan without needing the
    now-possibly-deleted `daily_plans` row it was created from - a plan
    regenerate deletes and recreates every `daily_plans` row with new ids,
    so `daily_plan_id` here is informational, not a live foreign key."""

    id: uuid.UUID
    study_plan_id: uuid.UUID
    daily_plan_id: uuid.UUID
    task_index: int
    user_id: uuid.UUID
    calendar_event_id: str
    created_at: datetime
    updated_at: datetime
