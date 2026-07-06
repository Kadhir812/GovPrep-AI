import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class TopicProgressModel(Base):
    """Per-topic progress: one row per (user, topic), updated in place -
    the same current-state role recall_schedule plays for spaced
    repetition, and the same opaque String topic_id vocabulary (no topics
    table exists, see recall-database.md). completion/average_score are
    fractions in [0, 1]; average_score and last_studied are nullable until
    a first score/study event exists."""

    __tablename__ = "topic_progress"
    __table_args__ = (UniqueConstraint("user_id", "topic_id", name="uq_topic_progress_user_id_topic_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    study_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    completion: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    average_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_studied: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
