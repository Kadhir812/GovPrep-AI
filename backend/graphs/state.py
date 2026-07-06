import uuid
from typing import Any, Literal, NotRequired, TypedDict


class GraphState(TypedDict):
    """Shared state shape carried across every per-agent graph
    (`graphs/study_graph.py`/`planner_graph.py`/`test_graph.py`/
    `recall_graph.py`) and `graphs/orchestrator_graph.py`, which routes a
    request to one of them by `agent`. Deliberately generic - not a union
    of each agent's own `*AgentState` (`agents/*/models/state.py`), which
    stay agent-specific (e.g. `StudyAgentState.user_query`,
    `RecallAgentState.topic_id`) and unchanged by this file's existence.

    No business logic: a plain TypedDict only - no defaults, no
    validation, no reducers, no `langgraph` import. Whatever node or graph
    reads this decides what `agent` means and how `response`/`metadata`
    get filled in; this file only names the shape."""

    # inputs - the incoming request
    user_id: uuid.UUID
    query: str
    agent: Literal["study", "planner", "test", "recall"]

    # outputs, filled in by whichever graph/node handles the request
    response: NotRequired[Any]
    metadata: NotRequired[dict[str, Any]]
