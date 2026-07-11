from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph

from agents.study.study_agent_pipeline import StudyAgentPipeline
from graphs.state import GraphState


def build_study_graph(study_pipeline: StudyAgentPipeline) -> CompiledStateGraph:
    """The first real `langgraph` graph in this codebase: `START -> Study
    Service -> END`, over the shared `GraphState` (graphs/state.py). "Study
    Service" is the already-built `StudyAgentPipeline`
    (agents/study/study_agent_pipeline.py) - query processing, intent
    detection, Agentic RAG retrieval, prompt building, answer generation,
    and response formatting all already happen inside `pipeline.run()`.

    No RAG implementation here: this graph never imports
    AgenticRagRetrieval, HybridRetriever, or anything under `rag/` -
    `StudyAgentPipeline` is reused exactly as the existing
    `POST /study/query` route reuses it (see api/v1/routes/study.py), just
    from a graph instead of a FastAPI handler.

    No business logic of its own: the one node forwards `state["query"]"
    to `study_pipeline.run()` and places the returned `StudyAgentResponse`
    on `state["response"]` unchanged - no formatting, no error handling
    beyond what the pipeline already raises (`EmbeddingError`/
    `AnswerGenerationError` propagate unchanged, same as the route).

    `state["metadata"]["document_ids"]` and `state["metadata"]["subjects"]`
    are the graph-side equivalents of `StudyQueryRequest.document_ids`/
    `.subjects` on the plain `/study/query` route: optional explicit lists
    scoping retrieval to the user's selected books/subjects. Absent/empty
    means unscoped."""

    async def call_study_service(state: GraphState) -> dict:
        request_metadata = state.get("metadata") or {}
        raw_document_ids = request_metadata.get("document_ids") or []
        document_ids = tuple(str(document_id) for document_id in raw_document_ids) or None
        raw_subjects = request_metadata.get("subjects") or []
        subjects = tuple(str(subject) for subject in raw_subjects) or None
        response = await study_pipeline.run(state["query"], document_ids=document_ids, subjects=subjects)
        return {"response": response}

    graph = StateGraph(GraphState)
    graph.add_node("study_service", call_study_service)
    graph.add_edge(START, "study_service")
    graph.add_edge("study_service", END)
    return graph.compile()
