from datetime import date

from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agents.orchestrator.recall_calendar_sync_service import RecallCalendarSyncService
from agents.orchestrator.recall_progress_sync_service import RecallProgressSyncService
from agents.recall.recall_pipeline import RecallPipeline
from graphs.state import GraphState


def _coerce_date(value: date | str | None) -> date | None:
    """Same JSON-boundary coercion as graphs/planner_graph.py's
    `_coerce_date` - `reference_date` arrives as a plain `str` when this
    graph is invoked over HTTP (api/v1/routes/orchestrator.py), since
    JSON has no `date` type and this endpoint deliberately has no
    per-agent typed schema. Mechanical parsing, not a business decision."""
    if value is None or isinstance(value, date):
        return value
    return date.fromisoformat(value)


def build_recall_graph(
    recall_pipeline: RecallPipeline,
    recall_progress_sync_service: RecallProgressSyncService,
    recall_calendar_sync_service: RecallCalendarSyncService,
) -> CompiledStateGraph:
    """`START -> recall_service -> progress_update -> calendar_sync -> END`
    over the shared `GraphState` (graphs/state.py), reusing three
    already-built services rather than reimplementing any of their logic:

    - `recall_service`: `RecallPipeline.run()` (agents/recall/recall_pipeline.py)
      - Load Data -> Calculate Trend -> Calculate Next Revision -> Save
      Schedule, unchanged.
    - `progress_update`: `RecallProgressSyncService.sync()`
      (agents/orchestrator/recall_progress_sync_service.py) - the new
      Recall-Agent-to-Progress bridge (the other half of the
      "score-tracking is unbuilt" gap `TestProgressSyncService` started
      closing for the Test Agent), given the `recall_service` node's
      already-computed result.
    - `calendar_sync`: `RecallCalendarSyncService.sync_event()`
      (agents/orchestrator/recall_calendar_sync_service.py) - the
      sync-only half of `generate_and_sync()`, split out specifically so
      this node can create/update the revision calendar event from the
      `recall_service` node's already-computed result without running
      `RecallPipeline.run()` a second time. `generate_and_sync()` itself
      is untouched and still used by `POST /calendar/sync/recall`.

    Each node hands its result forward on `state["response"]` for the
    next node to read - `recall_service` produces the `RecallPipelineResult`,
    `progress_update` overwrites it with the `RecallProgressSyncResult`,
    `calendar_sync` overwrites that with the final `RecallCalendarSyncResult`.
    No business logic of its own: no trend/interval math, no averaging,
    no event construction happen here - only reading the request/
    prior-result fields and forwarding to whichever service method is
    next."""

    async def call_recall_service(state: GraphState) -> dict:
        metadata = state.get("metadata") or {}
        recall_result = await recall_pipeline.run(
            user_id=state["user_id"],
            topic_id=metadata["topic_id"],
            reference_date=_coerce_date(metadata.get("reference_date")),
        )
        return {"response": recall_result}

    async def call_progress_update(state: GraphState) -> dict:
        recall_result = state["response"]
        sync_result = await recall_progress_sync_service.sync(recall_result)
        return {"response": sync_result}

    async def call_calendar_sync(state: GraphState) -> dict:
        progress_sync_result = state["response"]
        calendar_sync_result = await recall_calendar_sync_service.sync_event(progress_sync_result.recall_result)
        return {"response": calendar_sync_result}

    graph = StateGraph(GraphState)
    graph.add_node("recall_service", call_recall_service)
    graph.add_node("progress_update", call_progress_update)
    graph.add_node("calendar_sync", call_calendar_sync)

    graph.add_edge(START, "recall_service")
    graph.add_edge("recall_service", "progress_update")
    graph.add_edge("progress_update", "calendar_sync")
    graph.add_edge("calendar_sync", END)

    return graph.compile()
