import uuid
from dataclasses import dataclass
from datetime import date, datetime


@dataclass(frozen=True, slots=True)
class DailyPlanRecord:
    """The persisted-record shape of a `daily_plans` row - the same role
    ChunkRecord plays for chunks. `tasks` is the raw JSONB list this row
    was created with (see repositories/postgres/daily_plan_repository.py):
    `[{"type": ..., "subject": ..., "hours": ...}, ...]`, one dict per
    study task - today always exactly one, since StudyPlanGenerator emits
    one task per day, but the column itself is a list so a future
    multi-task day needs no schema change."""

    id: uuid.UUID
    study_plan_id: uuid.UUID
    plan_date: date
    tasks: list[dict]
    status: str
    created_at: datetime
    updated_at: datetime
