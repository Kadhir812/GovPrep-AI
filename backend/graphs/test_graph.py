import uuid

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agents.orchestrator.test_progress_sync_service import TestProgressSyncService
from agents.testmc.test_pipeline import TestPipeline
from domain.entities.student_answer import StudentAnswer
from graphs.state import GraphState


def _coerce_student_answers(value: list) -> list[StudentAnswer]:
    """Same JSON-boundary coercion as graphs/planner_graph.py's
    `_coerce_date` - over HTTP (api/v1/routes/orchestrator.py),
    `metadata["student_answers"]` arrives as a list of plain
    `{"question_id": ..., "answer_text": ...}` dicts, since JSON has no
    way to represent a `StudentAnswer` dataclass and this endpoint
    deliberately has no per-agent typed schema. Mechanical reconstruction,
    not a business decision - already-constructed `StudentAnswer`
    instances (e.g. from a direct, non-HTTP caller) pass through
    unchanged."""
    return [
        answer
        if isinstance(answer, StudentAnswer)
        else StudentAnswer(question_id=uuid.UUID(str(answer["question_id"])), answer_text=answer["answer_text"])
        for answer in value
    ]


def build_test_graph(
    test_pipeline: TestPipeline,
    test_progress_sync_service: TestProgressSyncService,
) -> CompiledStateGraph:
    """`START -> generate_test -> evaluate -> progress_update -> END` over
    the shared `GraphState` (graphs/state.py), reusing existing services:

    - `generate_test`: `TestPipeline.generate_test()`
      (agents/testmc/test_pipeline.py) - unchanged.
    - `evaluate`: `TestPipeline.submit()` - Evaluate + Store Results +
      Generate Analytics, unchanged; `TestPipeline`'s own docstring already
      explains why those three don't split into separate calls
      ("neither is reusing existing services").
    - `progress_update`: `TestProgressSyncService.sync()`
      (agents/orchestrator/test_progress_sync_service.py) - the new
      Test-Agent-to-Progress bridge, closing the "score-tracking is
      unbuilt" gap; get-or-creates the `topic_progress` row for the
      test's chapter and sets `average_score` to this attempt's
      percentage.

    Each node hands its result forward on `state["response"]` for the next
    node to read - `generate_test` produces the `GeneratedTest`,
    `evaluate` overwrites it with the `TestPipelineResult`,
    `progress_update` overwrites that with the final
    `TestProgressSyncResult`. Request fields that don't fit `query`/
    `response` (chapter/subject/difficulty/question_count for generation,
    student_answers for submission) travel in `state["metadata"]`, read by
    whichever node needs them - no business logic of its own: no
    generation/grading/analytics computation, no averaging math, only
    forwarding fields to whichever service call is next."""

    async def call_generate_test(state: GraphState) -> dict:
        metadata = state.get("metadata") or {}
        generated_test = await test_pipeline.generate_test(
            chapter=metadata["chapter"],
            subject=metadata["subject"],
            difficulty=metadata["difficulty"],
            question_count=metadata["question_count"],
        )
        return {"response": generated_test}

    async def call_evaluate(state: GraphState) -> dict:
        metadata = state.get("metadata") or {}
        generated_test = state["response"]
        pipeline_result = await test_pipeline.submit(
            test_id=generated_test.test.id,
            user_id=state["user_id"],
            student_answers=_coerce_student_answers(metadata["student_answers"]),
        )
        return {"response": pipeline_result}

    async def call_progress_update(state: GraphState) -> dict:
        metadata = state.get("metadata") or {}
        pipeline_result = state["response"]
        sync_result = await test_progress_sync_service.sync(
            user_id=state["user_id"],
            chapter=metadata["chapter"],
            evaluation=pipeline_result.evaluation,
        )
        return {"response": sync_result}

    graph = StateGraph(GraphState)
    graph.add_node("generate_test", call_generate_test)
    graph.add_node("evaluate", call_evaluate)
    graph.add_node("progress_update", call_progress_update)

    graph.add_edge(START, "generate_test")
    graph.add_edge("generate_test", "evaluate")
    graph.add_edge("evaluate", "progress_update")
    graph.add_edge("progress_update", END)

    return graph.compile()
