# Orchestrator Graph

Routes one request to one of the four per-agent graphs — `graphs/study_graph.py`/
`planner_graph.py`/`test_graph.py`/`recall_graph.py` — by `state["agent"]`, over the shared
`GraphState` (`graphs/state.py`). The last piece of the graph suite this session built: each
agent graph reuses that agent's existing pipeline/services (see each graph's own doc section —
[study-agent.md](study-agent.md), [planner-calendar-integration.md](planner-calendar-integration.md),
[test-progress-integration.md](test-progress-integration.md),
[recall-progress-integration.md](recall-progress-integration.md)); this graph reuses those four
graphs themselves, not their pieces.

## Workflow

```
build_orchestrator_graph(study_graph, planner_graph, test_graph, recall_graph)

START
  -> route_by_agent(state) = state["agent"]     reads the field, nothing else
       "study"   -> study_graph node   -> END
       "planner" -> planner_graph node -> END
       "test"    -> test_graph node    -> END
       "recall"  -> recall_graph node  -> END
```

Each of the four already-*compiled* graphs is added as a node exactly as its own
`build_*_graph()` returned it — `graph.add_node("study", study_graph)`, etc. This is LangGraph's
native "subgraph as a node" shape: since all five graphs share the identical `GraphState` schema,
no adapter, field remapping, or wrapper function is needed between the orchestrator and any of
the four — a compiled `StateGraph` is itself a valid node (it implements the same
`ainvoke`/`invoke` contract every plain node function does).

## No business logic

`route_by_agent` reads `state["agent"]` and returns it verbatim as the next node's name — no
validation, no default/fallback routing, no retry logic. An `agent` value outside
`{"study", "planner", "test", "recall"}` is already impossible per `GraphState`'s own `Literal`
type ([graphs/state.py](../backend/graphs/state.py)); this function doesn't defend against a
value its own input contract already rules out, the same "trust the typed contract, don't
re-validate it" posture every other graph node in this codebase has.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Shared state | `backend/graphs/state.py` | `GraphState` — `user_id`/`query`/`agent`/`response`/`metadata` |
| Orchestrator | `backend/graphs/orchestrator_graph.py` | `build_orchestrator_graph()` |
| Study graph | `backend/graphs/study_graph.py` | `build_study_graph()` — `START -> study_service -> END` |
| Planner graph | `backend/graphs/planner_graph.py` | `build_planner_graph()` — `START -> planner_service -> approval_check -> calendar_sync -> END` |
| Test graph | `backend/graphs/test_graph.py` | `build_test_graph()` — `START -> generate_test -> evaluate -> progress_update -> END` |
| Recall graph | `backend/graphs/recall_graph.py` | `build_recall_graph()` — `START -> recall_service -> progress_update -> calendar_sync -> END` |

## Verified behavior

Against fakes standing in for every underlying pipeline/service (no live Postgres/OpenAI/Google
in this session, consistent with every other graph's own verification): all four compiled
sub-graphs were built from fakes, composed into one orchestrator graph, and invoked with
`agent="study"`/`"planner"`/`"test"`/`"recall"` in turn. Each invocation reached exactly the
matching sub-graph (confirmed by the fakes recording their own calls) and returned that
sub-graph's real terminal `response` unchanged — proving the routing dispatches correctly and
that composing a graph as a node doesn't alter its own behavior.

## Known gaps / next steps

- ~~No API route~~ — now wired: `POST /api/v1/orchestrator/query` (see
  [orchestrator-api.md](orchestrator-api.md)) builds this graph from real dependencies and calls
  `ainvoke()`. Every *other* existing route still calls the underlying pipelines/services
  directly, unchanged. Verifying this wiring against a real running server (not fakes) surfaced
  and fixed a real bug the fake-based verification below never would have caught — a
  JSON-boundary type mismatch (`date`/`StudentAnswer` fields arriving as raw strings/dicts over
  HTTP) — see orchestrator-api.md's own "bug found and fixed" section.
- No intent classification — the caller must already know and set `state["agent"]`; nothing here
  infers which agent a natural-language `query` should route to (the Study Agent's own
  `IntentClassifier` classifies *within* Study, not across agents).
- No checkpointing/persistence — `graph.compile()` is called with no checkpointer, so there's no
  resumability or time-travel across a multi-turn conversation; each `ainvoke()` is a fresh,
  independent run.
- No cross-agent state — the orchestrator's `GraphState` is reset per call; a real multi-agent
  conversation (e.g. "generate a plan, then quiz me on it") would need explicit state hand-off
  this graph doesn't provide.
