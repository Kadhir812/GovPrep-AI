import uuid
from dataclasses import dataclass
from datetime import date, datetime

# Lifecycle: draft (created, awaiting review) -> active (approved) or
# rejected; regenerate returns a rejected plan to draft. Active is reachable
# ONLY through ApprovalService.approve().
PLAN_STATUS_DRAFT = "draft"
PLAN_STATUS_ACTIVE = "active"
PLAN_STATUS_REJECTED = "rejected"


@dataclass(frozen=True, slots=True)
class StudyPlan:
    id: uuid.UUID
    user_id: uuid.UUID
    exam_date: date
    daily_hours: float
    subjects: tuple[str, ...]
    status: str
    created_at: datetime
    updated_at: datetime
