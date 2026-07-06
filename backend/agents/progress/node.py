from agents.progress.models.state import ProgressAgentState
from services.progress.progress_pipeline import ProgressPipeline


class ProgressAgentNode:
    """LangGraph-shaped node for the Progress Service: receives a study
    update already placed on the state, calls the already-built
    ProgressPipeline (see services/progress/progress_pipeline.py) - never
    touches StudyTrackingService, ProgressAnalyticsService, or the
    repositories directly - and returns the post-save analytics (inside the
    pipeline's result) as a partial state update, the standard LangGraph
    node contract (state in, updated-keys-only dict out).

    No business logic of its own: no validation, no roll-up math, no
    persistence decisions - only forwarding the state's request fields to
    ProgressPipeline.run() and placing its result back on the state.
    StudyTrackingService's ValueError (blank topic / negative hours)
    propagates unchanged; how to surface it is the caller's concern, same
    as PlannerAgentNode.

    No graph either: no `langgraph` import (not a dependency of this
    project yet), no StateGraph/edges/compilation - this is the node
    function only, left ready to be added to a graph later without changes,
    the same posture as PlannerAgentNode, TestAgentNode, and
    RecallAgentNode."""

    def __init__(self, progress_pipeline: ProgressPipeline) -> None:
        self._progress_pipeline = progress_pipeline

    async def __call__(self, state: ProgressAgentState) -> dict:
        progress_result = await self._progress_pipeline.run(
            user_id=state["user_id"],
            topic_id=state["topic_id"],
            study_hours=state["study_hours"],
            completed=state.get("completed", False),
            studied_at=state.get("studied_at"),
        )
        return {"progress_result": progress_result}
