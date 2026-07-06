# Study Agent — State

Defines the shared state schema threaded through the Study Agent's future graph/pipeline. This is
a pure data shape only — no query processing, no retrieval, no LLM calls, and no methods live
here. It exists so every later Study Agent node (query processing, retrieval, answer generation,
...) reads and writes the same typed structure instead of each stage inventing its own.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Conversation turn | `backend/agents/study/models/conversation_turn.py` | `ConversationTurn` — one past exchange: `user_query`, `answer` |
| State schema | `backend/agents/study/models/state.py` | `StudyAgentState` — the full agent state `TypedDict` |

## Shape

```python
class StudyAgentState(TypedDict):
    user_query: str                                    # current turn's raw input
    conversation_history: list[ConversationTurn]        # prior turns, oldest first
    topic: NotRequired[str | None]                      # current study topic/subject, if tracked
    processed_query: NotRequired[ProcessedQuery | None] # from query-processing.md
    retrieved_chunks: NotRequired[list[ScoredChunk]]    # from hybrid-retrieval.md / retrieval-reranker.md
    answer: NotRequired[str | None]                     # final answer text
    citations: NotRequired[list[SourceCitation]]        # from citation-generator.md
```

## Why `TypedDict`, not a dataclass

Every RAG-stage domain entity (`ProcessedQuery`, `ScoredChunk`, `SourceCitation`, `RagResult`, ...)
is a `@dataclass(frozen=True, slots=True)` — appropriate for an immutable value produced once by
one stage. `StudyAgentState` is different: it's mutable, shared, progressively-filled state that a
graph of nodes reads from and writes back to across a run, and grows across turns via
`conversation_history`. `TypedDict` is the idiomatic shape for that in this codebase's declared AI
stack (LangGraph, see `skills/architecture.md`) — LangGraph graphs are conventionally typed with a
`TypedDict` (or Pydantic model) state schema, so this shape drops in as a LangGraph state type with
zero changes later, without importing `langgraph` today (LangGraph isn't a dependency yet — this
file only uses the standard-library `typing` module).

## Why fields reuse existing domain entities

`processed_query`, `retrieved_chunks`, and `citations` reuse `ProcessedQuery`, `ScoredChunk`, and
`SourceCitation` from `domain/entities/` directly rather than redefining Study-Agent-local
equivalents — those are already the exact output shapes of
[query-processing.md](query-processing.md), [hybrid-retrieval.md](hybrid-retrieval.md) /
[retrieval-reranker.md](retrieval-reranker.md), and [citation-generator.md](citation-generator.md).
One source of truth for each shape, consistent with how [rag-pipeline.md](rag-pipeline.md) wires
the same entities together.

## Why `conversation_history` needed a new type

Multi-turn state doesn't exist anywhere yet — [rag-pipeline.md](rag-pipeline.md) and
[prompt-builder.md](prompt-builder.md) both call out "no conversation history / multi-turn
support" as an explicit known gap, since `RagPipeline.run()` takes one question at a time. This is
the first stage to represent history, so `ConversationTurn` is a new, minimal frozen dataclass
(`user_query`, `answer`) — one past exchange, nothing else, so a future prompt-builder or planner
can replay prior turns without every stage having to know `StudyAgentState`'s full shape.

## Which fields are `NotRequired`

`user_query` and `conversation_history` are the only fields a caller must supply to start a run —
everything else (`topic`, `processed_query`, `retrieved_chunks`, `answer`, `citations`) is filled
in progressively by later nodes and marked `NotRequired`, so an initial state literal doesn't need
placeholder `None`/`[]` values for stages that haven't run yet.

## Known gaps / next steps

- No graph or nodes — this is the state shape only, per this task's explicit scope. The Study
  Agent's stages (intent detection, retrieval, prompt building, answer generation, response
  formatting) have since been built as standalone services wired by a sequential pipeline — see
  [study-agent.md](study-agent.md) — but they pass plain values rather than reading/writing this
  state; the TypedDict becomes load-bearing only when a LangGraph graph arrives.
- No LangGraph reducer annotations (e.g. `Annotated[list[...], operator.add]`) on
  `conversation_history` — appending a turn is left to whatever node writes it, since no graph
  wiring exists yet to make a reducer meaningful.
- No factory/default-state constructor — deliberately omitted so this file stays pure schema with
  no logic; a future `pipeline/` stage can own building an initial `StudyAgentState`.
