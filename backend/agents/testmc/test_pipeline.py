import uuid

from agents.testmc.analytics.analytics_service import AnalyticsService
from agents.testmc.evaluation.evaluation_service import EvaluationService
from agents.testmc.generation.test_generator_service import TestGeneratorService
from agents.testmc.models.test_pipeline_result import TestPipelineResult
from domain.entities.generated_test import GeneratedTest
from domain.entities.student_answer import StudentAnswer


class TestPipeline:
    """Orchestrates the Test Agent's full workflow: generate a test ->
    student submission -> evaluate -> store results -> generate analytics.
    Every step delegates to an already-built, standalone service -
    TestGeneratorService, EvaluationService, AnalyticsService - this class
    only sequences them, the same "purely sequential method calls, no
    LangGraph" shape as every other pipeline in this codebase (see
    services/knowledge_base/rag_pipeline.py,
    agents/study/study_agent_pipeline.py).

    Exposed as two methods, not one `run()`, because "Student Submission" is
    a genuine handoff point, not just an input parameter: a student's
    answers reference question ids that don't exist until generation has
    completed and the test has actually been shown to them. Collapsing
    generate+evaluate into a single call would make it impossible for a
    caller to ever construct valid student_answers - this was found by
    trying to write exactly that end-to-end call. Per this task's "No API",
    there is no interactive layer to wait on the student here either, so the
    caller is responsible for the gap between the two calls (present
    `generate_test()`'s questions to the student, collect their answers,
    then call `submit()`).

    "Evaluate" and "Store Results" are one call, not two, inside `submit()`:
    EvaluationService already stores the test_attempts/answers/scores rows
    atomically as part of grading (see
    agents/testmc/evaluation/evaluation_service.py), so splitting that into
    a separate step here would either re-open its transaction or duplicate
    its logic - neither is "reusing existing services"."""

    def __init__(
        self,
        test_generator_service: TestGeneratorService,
        evaluation_service: EvaluationService,
        analytics_service: AnalyticsService,
    ) -> None:
        self._test_generator_service = test_generator_service
        self._evaluation_service = evaluation_service
        self._analytics_service = analytics_service

    async def generate_test(self, chapter: str, subject: str, difficulty: str, question_count: int) -> GeneratedTest:
        """Step 1: Generate Test."""
        return await self._test_generator_service.generate(
            chapter=chapter, subject=subject, difficulty=difficulty, question_count=question_count
        )

    async def submit(
        self, test_id: uuid.UUID, user_id: uuid.UUID, student_answers: list[StudentAnswer]
    ) -> TestPipelineResult:
        """Steps 2-4: Student Submission (the student_answers argument) ->
        Evaluate -> Store Results -> Generate Analytics."""
        evaluation = await self._evaluation_service.evaluate(
            test_id=test_id, user_id=user_id, student_answers=student_answers
        )
        analytics = await self._analytics_service.get_analytics(evaluation.attempt_id)

        return TestPipelineResult(evaluation=evaluation, analytics=analytics)
