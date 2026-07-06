import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class StudySessionModel(Base):
    """Append-only log: one row per time a user studied a topic. The Recall
    Agent reads this to know what has been studied and when; the current
    per-topic state (last_studied etc.) lives denormalized on
    recall_schedule (see recall_schedule.py).

    topic_id is an opaque String identifier, not a foreign key - no topics
    table exists in this schema. Topics everywhere else are strings
    (questions.topic, analytics weak/strong topics, chunk section labels),
    so this column carries that same vocabulary."""

    __tablename__ = "study_sessions"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    studied_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    # Hours spent in this session - added for progress tracking (the table is
    # shared with the Progress schema, see progress-database.md). Nullable:
    # a session can be logged without a measured duration.
    study_hours: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
