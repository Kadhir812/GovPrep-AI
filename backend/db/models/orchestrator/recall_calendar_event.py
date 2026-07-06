import uuid
from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class RecallCalendarEventModel(Base):
    """One Google Calendar event per (user, topic) revision reminder -
    enforced by a unique constraint, updated in place across repeated
    syncs (the same one-row-per-key shape as recall_schedule). Owned by
    the Planner/Recall-Calendar integration layer
    (agents/orchestrator/), not by the Recall Agent's own schema
    (recall-database.md) or GoogleCalendarService
    (google-calendar-events.md)."""

    __tablename__ = "recall_calendar_events"
    __table_args__ = (
        UniqueConstraint("user_id", "topic_id", name="uq_recall_calendar_events_user_id_topic_id"),
    )

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    calendar_event_id: Mapped[str] = mapped_column(String(255), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
