# Orchestrator API

The first (and only) route that actually invokes the graph suite (`graphs/*.py`) — every other
endpoint in this app still calls pipelines/services directly, unchanged by this task. One
endpoint: `POST /api/v1/orchestrator/query`.

## Endpoint

```
POST /api/v1/orchestrator/query
Authorization: Bearer <token>            # required - user_id comes from here, never the body

{
  "intent": "study" | "planner" | "test" | "recall",
  "query": "optional free-text question (Study only reads this)",
  "user_id": "...",                      # accepted, but IGNORED - see "Request/response schemas" below
  "metadata": { ... }                    # whatever the target agent's graph needs, see below
}

-> 200 { "intent": "...", "response": <that graph's own result, shape varies by agent> }
```

`metadata` by agent (matches each graph's own node code, `graphs/*.py`):

| Agent | Required `metadata` keys |
|---|---|
| `study` | none — only `query` is read |
| `planner` | `exam_date` (ISO date string), `daily_hours`, `subjects` (list[str]); optional `start_date` |
| `test` | `chapter`, `subject`, `difficulty`, `question_count`; `student_answers` (list of `{question_id, answer_text}`) needed once evaluation runs |
| `recall` | `topic_id`; optional `reference_date` (ISO date string) |

## Wiring

```
POST /orchestrator/query
  -> OrchestratorQueryRequest (api/v1/schemas/orchestrator.py) - generic, no per-agent schema
  -> get_orchestrator_graph (api/v1/dependencies/orchestrator.py)
       -> get_study_graph    -> build_study_graph(get_study_agent_pipeline())
       -> get_planner_graph  -> build_planner_graph(get_planner_pipeline(), get_approval_service(),
                                                     get_planner_calendar_sync_service())
       -> get_test_graph     -> build_test_graph(get_test_pipeline(), get_test_progress_sync_service())
       -> get_recall_graph   -> build_recall_graph(get_recall_pipeline(), get_recall_progress_sync_service(),
                                                    get_recall_calendar_sync_service())
       -> build_orchestrator_graph(study_graph, planner_graph, test_graph, recall_graph)
  -> orchestrator_graph.ainvoke({user_id: current_user.id, query: request.query,
                                  agent: request.intent, metadata: request.metadata})
  -> jsonable_encoder(result["response"])
  -> OrchestratorQueryResponse(intent=result["agent"], response=<encoded>)
```

Every collaborator above is an **existing** provider function (`get_study_agent_pipeline`,
`get_planner_pipeline`, `get_approval_service`, `get_planner_calendar_sync_service`,
`get_recall_pipeline`, `get_recall_calendar_sync_service`, `get_topic_progress_repository`) —
reused exactly as every other route already reuses them. Two small new composition functions
were needed, both pure "wire existing pieces together," not new logic:

- `get_test_pipeline()` — `TestPipeline` itself had no DI function anywhere yet: the actual
  `POST /tests`/`POST /tests/{id}/submit` routes call `TestGeneratorService`/`EvaluationService`/
  `AnalyticsService` directly and never construct `TestPipeline` (see test-agent.md) - this
  endpoint is `TestPipeline`'s first real caller.
- `get_test_progress_sync_service()` / `get_recall_progress_sync_service()` — one-line
  compositions over `get_topic_progress_repository()`, the same repository `PATCH /progress/score`
  already uses.

## Request/response schemas

Both live in `api/v1/schemas/orchestrator.py`:

- **`OrchestratorQueryRequest`**: `intent` (the routing key - maps straight onto
  `GraphState["agent"]`, same values, renamed field), `query`, `user_id`, `metadata`.
  **`user_id` is accepted but not trusted** - the route still builds `GraphState["user_id"]` from
  the authenticated caller (`get_current_user`), never from this field, the same "user_id from
  the token, never the request body" posture every other route in this app already has. Verified
  directly: a request with a deliberately wrong `user_id` in the body still produced an error
  message referencing the *authenticated* user's real id, not the body's value - the field is
  genuinely inert, not silently trusted somewhere downstream.
- **`OrchestratorQueryResponse`**: `intent` (which graph ran) and `response` (that graph's own
  result, typed `Any`). `response` is **not** a per-agent schema - defining one per agent here
  would duplicate the field-by-field shaping each agent's own route already does
  (`StudyQueryResponse`, `SyncPlanResponse`, ...), exactly the duplication this task was scoped
  to avoid. Instead, the route runs the graph's raw dataclass result through FastAPI's own
  generic `jsonable_encoder` *before* constructing `OrchestratorQueryResponse` - so the `Any`
  field always holds already-JSON-safe data (nested dicts/lists/primitives) by the time Pydantic
  sees it, never a raw dataclass Pydantic would otherwise have to guess how to serialize itself.
  Verified with a real dataclass carrying a nested UUID and a tuple of citations: round-tripped
  through `model_dump(mode="json")` -> `json.dumps` -> `json.loads` cleanly.

## No exception mapping (accepted gap)

Every other route in this app maps its own specific exceptions to HTTP status codes (e.g.
`PlanNotFoundError` -> 404 in `routes/plans.py`). This route does not: an unhandled exception from
any underlying pipeline/service (`InsufficientRecallHistoryError`, `GoogleCalendarNotConnectedError`,
`EmbeddingError`, ...) propagates as a plain 500. Replicating all four routes' `except` blocks
here would itself be the duplicated business logic this task explicitly ruled out ("no
duplicated business logic"). A future task could add mapping if this endpoint becomes a real
client-facing surface; today it exists to prove the graph suite is reachable from the app at all.

## A real bug found and fixed while verifying this against a live server

`state["metadata"]` crosses an actual JSON boundary here, unlike every previous graph
verification this session (which passed already-typed Python objects - `date`, `StudentAnswer` -
directly from test code). Over real HTTP:

- `metadata["exam_date"]`/`metadata.get("start_date")` (Planner) and
  `metadata.get("reference_date")` (Recall) arrive as plain `str`, not `date` — JSON has no date
  type. `PlannerPipeline.run()`/`RecallPipeline.run()` expect real `date` objects and crashed
  (`TypeError: '<' not supported between instances of 'str' and 'datetime.date'`) the first time
  this was tried against a running server.
- `metadata["student_answers"]` (Test) arrives as a list of plain `{"question_id": ...,
  "answer_text": ...}` dicts, not `StudentAnswer` instances, for the same reason.

Fixed in the graph nodes themselves (`graphs/planner_graph.py`/`recall_graph.py`/`test_graph.py`),
each adding a small `_coerce_*` helper at exactly the point the node already reads that metadata
key by name — mechanical JSON-boundary type reconstruction (the same thing Pydantic/FastAPI does
automatically for every other route's typed schema fields), not a new business decision. Every
other route avoids this problem entirely by having its own typed request schema
(`CreatePlanRequest.exam_date: date`, etc.); this endpoint deliberately has none, to avoid
duplicating each agent's own request validation — which is exactly what created the gap. Caught
by actually running the server and calling the endpoint with real JSON, not by unit-testing the
graphs with pre-typed Python fakes (which is all every earlier graph verification this session
had done).

## Verified behavior

Against the **live Postgres container** and the **real OpenAI/Google Calendar accounts** this
project is configured with (a real server process, a real registered+logged-in user, real HTTP
requests via curl):

- **Study**: request reached `StudyAgentPipeline.run()` -> `AgenticRagRetrieval` ->
  `RagRetrievalService.retrieve()` -> `OpenAIEmbeddingService.embed_query()` — a real call to
  OpenAI's embeddings endpoint, which failed with `insufficient_quota` (the configured account's
  billing/quota, confirmed by reproducing the identical error calling `OpenAIEmbeddingService`
  directly, outside the graph entirely) — not a wiring defect.
- **Recall**: request reached `RecallService.recommend()`, ran a real query against
  `revision_history`, and correctly raised `InsufficientRecallHistoryError` for a topic this
  brand-new user had never studied — the real, expected domain exception, propagating unhandled
  exactly as designed above.
- **Planner**: after the date-coercion fix, a real request created a genuine `active` study plan
  with a full daily schedule (confirmed by a direct SQL read: `status='active'`, `exam_date`
  correctly a `date`, 10 `daily_plans` rows with alternating subjects) — `planner_service` and
  `approval_check` both committed for real — then correctly raised
  `GoogleCalendarNotConnectedError` at `calendar_sync`, since this test user never completed
  Google OAuth (no real Google credentials are exercised in this environment, same posture as
  every other Calendar verification this project has done).
- **Request/response schema round-trip** (a second live server, after `intent`/`user_id` were
  added): the OpenAPI schema was inspected directly and confirmed both models' exact field sets;
  a real request with `intent="recall"` and a deliberately wrong `user_id` in the body still 500'd
  with `InsufficientRecallHistoryError` referencing the *authenticated* user's real id, not the
  body's value.

Test users and all seeded rows were cleaned up after verification.

## Known gaps / next steps

- No exception-to-status-code mapping (see above) — a genuine 500 for every domain-level failure
  today (not-connected Google Calendar, no revision history, invalid plan input, ...).
- No intent classification — the caller must already know and set `intent`; nothing infers it
  from `query` across agents (Study's own `IntentClassifier` only classifies *within* Study).
- `user_id` on the request is accepted but inert — present for schema-shape completeness only,
  never wired to anything (a deliberate choice, not an oversight; see "Request/response schemas").
- Test and Recall routes couldn't be verified to a clean 200 in this environment: Test needs
  working OpenAI quota (the configured account's is exhausted); Recall/Planner's calendar step
  needs a real completed Google OAuth connection (no real Google credentials here). Both failures
  observed were the correct, expected exceptions for those missing preconditions, not code
  defects — see "Verified behavior" above.
- No checkpointing/persistence and no cross-agent state carryover — same gaps
  `docs/orchestrator-graph.md` already lists for the graph itself; this route doesn't add any.
