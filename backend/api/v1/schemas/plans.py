import uuid
from datetime import date, datetime

from pydantic import BaseModel


class CreatePlanRequest(BaseModel):
    """Raw plan inputs, passed through as-is: acceptance rules (past date,
    hour bounds, subject normalization) belong to PlanInputValidator inside
    PlannerPipeline, not to this schema - duplicating them here would give
    two sources of truth for what a valid plan input is."""

    exam_date: date
    daily_hours: float
    subjects: list[str]


class StudyPlanResponse(BaseModel):
    id: uuid.UUID
    user_id: uuid.UUID
    exam_date: date
    daily_hours: float
    subjects: list[str]
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = {"from_attributes": True}


class PlannedDayResponse(BaseModel):
    plan_date: date
    day_type: str
    subject: str | None
    hours: float

    model_config = {"from_attributes": True}


class WeeklyMilestoneResponse(BaseModel):
    week_number: int
    week_start: date
    week_end: date
    subjects: list[str]
    revision_day: date | None
    mock_test_day: date | None
    total_study_hours: float

    model_config = {"from_attributes": True}


class MonthlyMilestoneResponse(BaseModel):
    month_start: date
    subjects: list[str]
    total_study_hours: float

    model_config = {"from_attributes": True}


class ScheduleResponse(BaseModel):
    daily_schedule: list[PlannedDayResponse]
    weekly_milestones: list[WeeklyMilestoneResponse]
    monthly_milestones: list[MonthlyMilestoneResponse]

    model_config = {"from_attributes": True}


class SavedStudyPlanResponse(BaseModel):
    """Mirrors SavedStudyPlan: the persisted plan row plus the in-memory
    schedule, so create/regenerate responses carry the full plan without
    the client re-reading the period tables."""

    plan: StudyPlanResponse
    schedule: ScheduleResponse

    model_config = {"from_attributes": True}
