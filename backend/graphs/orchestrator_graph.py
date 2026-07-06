from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from graphs.state import GraphState


def build_orchestrator_graph(
    study_graph: CompiledStateGraph,
    planner_graph: CompiledStateGraph,
    test_graph: CompiledStateGraph,
    recall_graph: CompiledStateGraph,
) -> CompiledStateGraph:
    """Routes one request to one of the four already-built agent graphs
    (`graphs/study_graph.py`/`planner_graph.py`/`test_graph.py`/
    `recall_graph.py`) by `state["agent"]`, over the shared `GraphState`
    (graphs/state.py). Reuses existing graphs, not their pieces: each
    compiled subgraph is added as a node exactly as `build_study_graph()`
    etc. already returned it - the same shared-`GraphState` "subgraph as a
    node" shape LangGraph supports natively, so no adapter or field
    remapping is needed between this graph and any of the four.

    No business logic of its own: `route_by_agent` only reads
    `state["agent"]` and returns it as the next node's name - no
    validation, no fallback/default routing, no retries. An `agent` value
    outside `{"study", "planner", "test", "recall"}` is already impossible
    per `GraphState`'s own `Literal` type; this function does not defend
    against a value its own input contract rules out."""

    def route_by_agent(state: GraphState) -> str:
        return state["agent"]

    graph = StateGraph(GraphState)
    graph.add_node("study", study_graph)
    graph.add_node("planner", planner_graph)
    graph.add_node("test", test_graph)
    graph.add_node("recall", recall_graph)

    graph.add_conditional_edges(
        START,
        route_by_agent,
        {"study": "study", "planner": "planner", "test": "test", "recall": "recall"},
    )

    graph.add_edge("study", END)
    graph.add_edge("planner", END)
    graph.add_edge("test", END)
    graph.add_edge("recall", END)

    return graph.compile()
