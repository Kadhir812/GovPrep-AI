import uuid
from datetime import date, datetime

from sqlalchemy import Date, DateTime, Float, ForeignKey, UniqueConstraint, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class DailyStatisticModel(Base):
    """One row per (user, calendar day): hours studied that day and the
    average score of that day's assessments (nullable - a study day with no
    test/revision has no score). stat_date is a Date and is indexed - "this
    week's/month's statistics" range scans are the table's primary query,
    the same day-granularity reasoning as recall_schedule.next_revision."""

    __tablename__ = "daily_statistics"
    __table_args__ = (UniqueConstraint("user_id", "stat_date", name="uq_daily_statistics_user_id_stat_date"),)

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    stat_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    study_hours: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    average_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
