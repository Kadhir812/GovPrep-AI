from agents.testmc.models.state import TestAgentState
from agents.testmc.test_pipeline import TestPipeline


class TestAgentNode:
    """LangGraph-shaped node for the Test Agent: receives a request already
    placed on the state (`action` plus whichever fields it needs), calls the
    already-built TestPipeline (see agents/testmc/test_pipeline.py) - never
    touches TestGeneratorService, EvaluationService, or AnalyticsService
    directly - and returns the response as a partial state update, the
    standard LangGraph node contract (state in, updated-keys-only dict out,
    merged back onto the state by whatever graph eventually calls this).

    No business logic of its own: no generation/grading/analytics
    computation happens here, only reading the requested action and
    forwarding to whichever TestPipeline method it maps to - the same
    "dispatch by discriminator, not decide anything" shape as
    DocumentParser/MetadataExtractor's dispatch-by-file_type facades
    elsewhere in this codebase.

    No graph either: no `langgraph` import (not a dependency of this project
    yet), no StateGraph/edges/compilation - this is the node function only,
    left ready to be added to a graph later without changes, the same
    posture study-agent-state.md left StudyAgentState in before any graph
    existed."""

    def __init__(self, test_pipeline: TestPipeline) -> None:
        self._test_pipeline = test_pipeline

    async def __call__(self, state: TestAgentState) -> dict:
        action = state["action"]

        if action == "generate":
            generated_test = await self._test_pipeline.generate_test(
                chapter=state["chapter"],
                subject=state["subject"],
                difficulty=state["difficulty"],
                question_count=state["question_count"],
            )
            return {"generated_test": generated_test}

        if action == "submit":
            pipeline_result = await self._test_pipeline.submit(
                test_id=state["test_id"],
                user_id=state["user_id"],
                student_answers=state["student_answers"],
            )
            return {"pipeline_result": pipeline_result}

        raise ValueError(f"Unsupported action: {action!r}")
