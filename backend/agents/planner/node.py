from agents.planner.models.state import PlannerAgentState
from agents.planner.planner_pipeline import PlannerPipeline


class PlannerAgentNode:
    """LangGraph-shaped node for the Planner Agent: receives a plan-creation
    request already placed on the state, calls the already-built
    PlannerPipeline (see planner_pipeline.py) - never touches
    PlanInputValidator, StudyPlanGenerator, or PlannerService directly - and
    returns the saved draft as a partial state update, the standard
    LangGraph node contract (state in, updated-keys-only dict out, merged
    back onto the state by whatever graph eventually calls this).

    No business logic of its own: no validation, no schedule generation, no
    persistence decisions happen here - only forwarding the state's request
    fields to PlannerPipeline.run() and placing its result back on the
    state. Validation failures (PlanValidationError subclasses) propagate
    unchanged; how to surface them is the caller's concern, same as
    TestAgentNode (agents/testmc/node.py).

    No graph either: no `langgraph` import (not a dependency of this project
    yet), no StateGraph/edges/compilation - this is the node function only,
    left ready to be added to a graph later without changes, the same
    posture as TestAgentNode and study-agent-state.md."""

    def __init__(self, planner_pipeline: PlannerPipeline) -> None:
        self._planner_pipeline = planner_pipeline

    async def __call__(self, state: PlannerAgentState) -> dict:
        saved_plan = await self._planner_pipeline.run(
            user_id=state["user_id"],
            exam_date=state["exam_date"],
            daily_hours=state["daily_hours"],
            subjects=state["subjects"],
            start_date=state.get("start_date"),
        )
        return {"saved_plan": saved_plan}
