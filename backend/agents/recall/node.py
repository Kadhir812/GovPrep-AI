from agents.recall.models.state import RecallAgentState
from agents.recall.recall_pipeline import RecallPipeline


class RecallAgentNode:
    """LangGraph-shaped node for the Recall Agent: receives a recall request
    already placed on the state, calls the already-built RecallPipeline (see
    agents/recall/recall_pipeline.py) - never touches RecallService, the
    repositories, or either algorithm directly - and returns the saved
    schedule (inside the pipeline's result) as a partial state update, the
    standard LangGraph node contract (state in, updated-keys-only dict out).

    No business logic of its own: no loading, no trend/interval math, no
    persistence decisions - only forwarding the state's request fields to
    RecallPipeline.run() and placing its result back on the state.
    InsufficientRecallHistoryError propagates unchanged; how to surface it
    is the caller's concern, same as PlannerAgentNode.

    No graph either: no `langgraph` import (not a dependency of this project
    yet), no StateGraph/edges/compilation - this is the node function only,
    left ready to be added to a graph later without changes, the same
    posture as PlannerAgentNode and TestAgentNode."""

    def __init__(self, recall_pipeline: RecallPipeline) -> None:
        self._recall_pipeline = recall_pipeline

    async def __call__(self, state: RecallAgentState) -> dict:
        recall_result = await self._recall_pipeline.run(
            user_id=state["user_id"],
            topic_id=state["topic_id"],
            reference_date=state.get("reference_date"),
        )
        return {"recall_result": recall_result}
