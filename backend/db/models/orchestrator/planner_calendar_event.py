import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Integer, String, UniqueConstraint, DateTime, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class PlannerCalendarEventModel(Base):
    """One Google Calendar event per study task - enforced by a unique
    constraint on `(daily_plan_id, task_index)`, updated in place across
    repeated syncs of the same daily_plan row (the same one-row-per-key
    shape as `recall_calendar_events`). Owned by the Planner-Calendar
    integration layer (agents/orchestrator/), not by the Planner Agent's
    own schema (planner-agent.md) or `GoogleCalendarService`
    (google-calendar-events.md).

    `study_plan_id` is a real FK (cascades with the plan); `daily_plan_id`
    is plain data, not a FK - a plan regenerate deletes and recreates
    every `daily_plans` row with new ids, and this table must keep
    `calendar_event_id` reachable (via `study_plan_id`) after that so a
    caller can still delete the old Google events, which an FK cascade
    from `daily_plans` would prevent."""

    __tablename__ = "planner_calendar_events"
    __table_args__ = (
        UniqueConstraint("daily_plan_id", "task_index", name="uq_planner_calendar_events_daily_plan_id_task_index"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    study_plan_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("study_plans.id", ondelete="CASCADE"), nullable=False, index=True
    )
    daily_plan_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), nullable=False, index=True)
    task_index: Mapped[int] = mapped_column(Integer, nullable=False)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    calendar_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
