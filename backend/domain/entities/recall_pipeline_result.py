from dataclasses import dataclass

from domain.entities.recall_recommendation import RecallRecommendation
from domain.entities.recall_schedule_record import RecallScheduleRecord


@dataclass(frozen=True, slots=True)
class RecallPipelineResult:
    """RecallPipeline's output: the recommendation that was computed and the
    recall_schedule row it was persisted into (with generated id/timestamps),
    so a caller can render both without re-reading the table - the same
    result-with-its-persistence shape as SavedStudyPlan{plan, schedule}."""

    recommendation: RecallRecommendation
    schedule: RecallScheduleRecord
