from datetime import date

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agents.orchestrator.planner_calendar_sync_service import PlannerCalendarSyncService
from agents.planner.approval_service import ApprovalService
from agents.planner.planner_pipeline import PlannerPipeline
from graphs.state import GraphState


def _coerce_date(value: date | str | None) -> date | None:
    """`state["metadata"]` crosses a JSON boundary when this graph is
    invoked over HTTP (see api/v1/routes/orchestrator.py) - JSON has no
    `date` type, so a caller's `"2026-12-01"` arrives as a plain `str`,
    not a `date`. Every other route avoids this via a typed Pydantic
    schema field (e.g. `CreatePlanRequest.exam_date: date`), which FastAPI
    parses automatically before the pipeline ever sees it; this generic
    endpoint has no per-agent schema (by design, to avoid duplicating
    each agent's own request validation), so the same mechanical
    ISO-8601-string-to-`date` coercion happens here instead, at the exact
    point this node already reads the field by name. Not a business
    decision - the same parsing Pydantic/FastAPI would have done."""
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)


def build_planner_graph(
    planner_pipeline: PlannerPipeline,
    approval_service: ApprovalService,
    planner_calendar_sync_service: PlannerCalendarSyncService,
) -> CompiledStateGraph:
    """`START -> planner_service -> approval_check -> calendar_sync -> END`
    over the shared `GraphState` (graphs/state.py), reusing three
    already-built services rather than reimplementing any of their logic:

    - `planner_service`: `PlannerPipeline.run()` (agents/planner/planner_pipeline.py)
      - Validate Input -> Generate Plan -> Save Draft, unchanged.
    - `approval_check`: `ApprovalService.approve()` (agents/planner/approval_service.py)
      - draft -> active, unchanged; `InvalidPlanTransitionError`/
      `PlanNotFoundError` propagate as-is.
    - `calendar_sync`: `PlannerCalendarSyncService.sync_events()`
      (agents/orchestrator/planner_calendar_sync_service.py) - the
      sync-only half of `approve_and_sync()`, split out specifically so
      this node can create events for the plan `approval_check` just
      approved without calling `ApprovalService.approve()` a second time
      (not idempotent - would raise `InvalidPlanTransitionError` on an
      already-active plan). `approve_and_sync()` itself is untouched and
      still used by `POST /calendar/sync/plan/{plan_id}`.

    Each node hands its result forward on `state["response"]` for the next
    node to read - `planner_service` produces the draft `SavedStudyPlan`,
    `approval_check` overwrites it with the active `StudyPlan`,
    `calendar_sync` overwrites that with the final `PlanCalendarSyncResult`.
    No business logic of its own: no validation, no approval-rule
    decisions, no event construction happen here - only reading the
    request/prior-result fields and forwarding to whichever service method
    is next."""

    async def call_planner_service(state: GraphState) -> dict:
        metadata = state.get("metadata") or {}
        saved_plan = await planner_pipeline.run(
            user_id=state["user_id"],
            exam_date=_coerce_date(metadata["exam_date"]),
            daily_hours=metadata["daily_hours"],
            subjects=metadata["subjects"],
            start_date=_coerce_date(metadata.get("start_date")),
        )
        return {"response": saved_plan}

    async def call_approval_check(state: GraphState) -> dict:
        saved_plan = state["response"]
        approved_plan = await approval_service.approve(saved_plan.plan.id)
        return {"response": approved_plan}

    async def call_calendar_sync(state: GraphState) -> dict:
        approved_plan = state["response"]
        sync_result = await planner_calendar_sync_service.sync_events(approved_plan)
        return {"response": sync_result}

    graph = StateGraph(GraphState)
    graph.add_node("planner_service", call_planner_service)
    graph.add_node("approval_check", call_approval_check)
    graph.add_node("calendar_sync", call_calendar_sync)

    graph.add_edge(START, "planner_service")
    graph.add_edge("planner_service", "approval_check")
    graph.add_edge("approval_check", "calendar_sync")
    graph.add_edge("calendar_sync", END)

    return graph.compile()
