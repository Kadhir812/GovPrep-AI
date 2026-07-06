import time
import uuid

from agents.testmc.evaluation.evaluation_service import EvaluationService
from core.test_metrics import record_score, test_evaluation_latency_seconds, tests_submitted_total
from domain.entities.evaluation_result import EvaluationResult
from domain.entities.student_answer import StudentAnswer


class InstrumentedEvaluationService:
    """Prometheus decorator around an EvaluationService: times evaluate()
    into test_evaluation_latency_seconds and, on success, increments
    tests_submitted_total and records the attempt's score into the running
    average_test_score, without altering the wrapped service's behavior. Any
    exception is re-raised unchanged after latency is recorded."""

    def __init__(self, inner: EvaluationService) -> None:
        self._inner = inner

    async def evaluate(
        self, test_id: uuid.UUID, user_id: uuid.UUID, student_answers: list[StudentAnswer]
    ) -> EvaluationResult:
        start_time = time.perf_counter()
        try:
            result = await self._inner.evaluate(test_id=test_id, user_id=user_id, student_answers=student_answers)
        finally:
            test_evaluation_latency_seconds.observe(time.perf_counter() - start_time)

        tests_submitted_total.inc()
        record_score(result.percentage)

        return result
