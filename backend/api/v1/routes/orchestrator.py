from typing import Annotated

from fastapi import APIRouter, Depends
from fastapi.encoders import jsonable_encoder
from langgraph.graph.state import CompiledStateGraph

from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.orchestrator import get_orchestrator_graph
from api.v1.schemas.orchestrator import OrchestratorQueryRequest, OrchestratorQueryResponse
from domain.entities.user import User

router = APIRouter(prefix="/orchestrator", tags=["orchestrator"])


@router.post("/query", response_model=OrchestratorQueryResponse)
async def query_orchestrator(
    request: OrchestratorQueryRequest,
    orchestrator_graph: Annotated[CompiledStateGraph, Depends(get_orchestrator_graph)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> OrchestratorQueryResponse:
    """The one route wiring the graph suite (graphs/*.py) into the app:
    builds the shared `GraphState` (graphs/state.py) from the request and
    the authenticated user, invokes `orchestrator_graph.ainvoke()`, and
    returns its terminal state's `agent`/`response` as `intent`/`response`.
    `request.intent` maps straight onto `GraphState["agent"]` - same
    routing key, renamed field. `request.user_id` is accepted but ignored;
    `state["user_id"]` always comes from the authenticated caller, never
    the request body (see OrchestratorQueryRequest's own docstring).

    `response` is run through `jsonable_encoder` before being placed on
    `OrchestratorQueryResponse` - the graph's result is one of several
    different dataclasses depending on which agent ran
    (`StudyAgentResponse`, `PlanCalendarSyncResult`,
    `TestProgressSyncResult`, `RecallCalendarSyncResult`), and
    `jsonable_encoder` already serializes dataclasses/UUIDs/datetimes
    generically; doing this explicitly, before Pydantic ever sees the
    value, means the response schema's `Any` field always holds
    already-JSON-safe data rather than a raw dataclass Pydantic would
    otherwise have to guess how to serialize. Writing a per-agent
    response schema here would duplicate the field-by-field mapping every
    other route's own response schema already does.

    No business logic of its own, and none duplicated from any other
    route: routing (which agent's graph runs) is
    `orchestrator_graph`'s own `route_by_agent`, and each agent's own work
    is exactly the pipeline/service calls its own existing route already
    makes. Exceptions from any underlying pipeline/service propagate
    unhandled - no per-agent exception-to-status-code mapping here,
    unlike every other route - since replicating four different routes'
    `except` blocks would itself be the duplicated business logic this
    endpoint was scoped to avoid (see docs/orchestrator-api.md)."""
    result = await orchestrator_graph.ainvoke(
        {
            "user_id": current_user.id,
            "query": request.query,
            "agent": request.intent,
            "metadata": request.metadata,
        }
    )
    return OrchestratorQueryResponse(intent=result["agent"], response=jsonable_encoder(result.get("response")))
