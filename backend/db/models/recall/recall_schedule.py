import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class RecallScheduleModel(Base):
    """Current spaced-repetition state: exactly one row per (user, topic) -
    enforced by a unique constraint - updated in place as the user studies
    and revises. Event history lives in study_sessions / revision_history;
    this table answers "what should this user revise next, and how is each
    topic doing right now" without scanning the logs.

    - last_studied / last_revision are event timestamps (last_revision
      nullable: a studied topic may never have been revised yet).
    - next_revision is a Date, not a timestamp - "revise on this day", the
      same day-granularity as daily_plans.plan_date - and is indexed since
      "what's due on/before today" is the table's primary query.
    - accuracy / confidence / difficulty are the rolling current values,
      nullable until the first revision produces them.
    - missed_count counts scheduled revisions that came due and weren't
      done; the future Recall service owns when that increments.
    - status is String(50) with vocabulary owned by the future Recall
      service, same precedent as test_attempts.status and planner statuses -
      not a Postgres enum."""

    __tablename__ = "recall_schedule"
    __table_args__ = (UniqueConstraint("user_id", "topic_id", name="uq_recall_schedule_user_id_topic_id"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    last_studied: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    last_revision: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    next_revision: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    accuracy: Mapped[float | None] = mapped_column(Float, nullable=True)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    missed_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    difficulty: Mapped[str | None] = mapped_column(String(50), nullable=True)
    status: Mapped[str] = mapped_column(String(50), nullable=False, default="pending")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
