import uuid
from datetime import datetime

from sqlalchemy import DateTime, Float, ForeignKey, String, func
from sqlalchemy.dialects.postgresql import UUID
from sqlalchemy.orm import Mapped, mapped_column

from db.session import Base


class RevisionHistoryModel(Base):
    """Append-only log: one row per completed revision of a topic, with the
    outcome measured at that revision. accuracy is the fraction of recall
    questions answered correctly in that revision (0.0-1.0); confidence is
    the user's self-reported confidence for that revision, nullable because
    reporting it is optional. Rows are never updated - the rolling current
    values live on recall_schedule, the same event-log vs current-state
    split as plan_status vs study_plans.status (see planner models)."""

    __tablename__ = "revision_history"

    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        UUID(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic_id: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    revised_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    accuracy: Mapped[float] = mapped_column(Float, nullable=False)
    confidence: Mapped[float | None] = mapped_column(Float, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
