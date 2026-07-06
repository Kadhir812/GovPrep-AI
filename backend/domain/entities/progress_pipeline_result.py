from dataclasses import dataclass

from domain.entities.progress_analytics import ProgressAnalytics
from domain.entities.study_tracking_result import StudyTrackingResult


@dataclass(frozen=True, slots=True)
class ProgressPipelineResult:
    """ProgressPipeline's output: the analytics snapshot as it stands after
    the update (the pipeline's headline result) alongside the tracking
    result that produced it (the logged session and the two updated
    progress rows, with generated ids/timestamps) - the same
    result-with-its-derivation shape as TestPipelineResult{evaluation,
    analytics} and RecallPipelineResult{recommendation, schedule}."""

    tracking: StudyTrackingResult
    analytics: ProgressAnalytics
