import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class StudyProgressModel(Base):
    """Overall progress summary: exactly one row per user (unique user_id),
    rolled up across all topics and updated in place. completion and
    average_score are fractions in [0, 1] (the accuracy/confidence
    convention from the recall schema); average_score and last_studied are
    nullable - a brand-new user has no scores and no study events, and NULL
    beats a fabricated 0 that would read as "scored zero"."""

    __tablename__ = "study_progress"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, unique=True, index=True
    )
    study_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    completion: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    average_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    last_studied: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
