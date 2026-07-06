from dataclasses import dataclass

from domain.entities.analytics_result import AnalyticsResult
from domain.entities.evaluation_result import EvaluationResult


@dataclass(frozen=True, slots=True)
class TestPipelineResult:
    evaluation: EvaluationResult
    analytics: AnalyticsResult
