# Recall Agent — Pipeline

Wires the Recall Agent's stages into one workflow that ends in persistence: Load Data →
Calculate Trend → Calculate Next Revision → **Save Schedule** → Return Result. This is the write
stage every earlier recall doc called a known gap — the first thing in the codebase that
actually writes a `recall_schedule` row. Purely sequential method calls — no LangGraph, no API.

## Workflow

```
run(user_id, topic_id, reference_date=today)
  -> Load Data + Calculate Trend + Calculate Next Revision
        = RecallService.recommend()            (one reused call - see recall-service.md)
  -> Save Schedule
        = IRecallScheduleRepository.create / .update, one IUnitOfWork transaction
  -> RecallPipelineResult{recommendation, schedule}
```

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Pipeline | `backend/agents/recall/recall_pipeline.py` | `RecallPipeline` — the workflow above |
| Result entity | `backend/domain/entities/recall_pipeline_result.py` | `RecallPipelineResult` — recommendation + the persisted row |

Everything else is reused: `RecallService` (which internally runs `ForgettingTrendService` and
`RecallIntervalCalculator`), the three recall repositories, and `IUnitOfWork` — no new
algorithms, no new storage abstractions.

## What Save Schedule writes

The row is upserted — created with column defaults if this `(user, topic)` has never been
scheduled, updated in place otherwise — and carries exactly what this run computed or observed:

| Column | Written value |
|---|---|
| `next_revision` | The recommendation's date |
| `accuracy` | `1 − forgetting_score` — the rolling recency-weighted retention, matching the column's documented "rolling current value" meaning |
| `last_revision` | The latest revision's timestamp |
| `last_studied` | The latest memory event (later of last revision / last study session — the same definition `recommend()` uses for the gap) |
| `confidence` | The latest revision's self-report, else the stored rolling value |
| `missed_count`, `difficulty`, `status` | **Not touched on update** (create uses column defaults): this run observed a completed analysis, not a missed revision or a difficulty change — writing fields it has no new information about would silently erase state another flow owns |

The save runs in one `IUnitOfWork` transaction; a failure rolls back and re-raises.
`InsufficientRecallHistoryError` from `recommend()` propagates before anything is written.

## Accepted tradeoff

The save step re-reads revisions/sessions/schedule even though `recommend()` just loaded them —
`RecallService`'s read-only contract returns only its recommendation, and that contract is
documented and kept. One extra round of three indexed single-`(user, topic)` SELECTs per run is
the price of not widening the service's interface; revisit only if this ever runs hot.

## Verified behavior

End-to-end against the **live Postgres container** (real service, repositories, algorithms, and
`SqlAlchemyUnitOfWork`): the create path saved a row whose `next_revision`/`accuracy`/
`confidence` matched the returned recommendation, with `missed_count 0`/`status pending` from
column defaults; after manually setting `missed_count=2, difficulty='hard', status='scheduled'`
and adding a newer revision, a second run **updated the same row in place** (same id, still one
row) — recomputing `next_revision`, rolling `accuracy`/`confidence` forward, and preserving all
three untouched fields; notably the new date moved *earlier* despite better accuracy, because
the 1-day-old revision shrank the gap anchor and the 2 misses compounded — the adaptive behavior
working end-to-end. A no-history topic raised `InsufficientRecallHistoryError` with no row
created; a simulated commit failure rolled back and propagated. Test data cascade-deleted.

## LangGraph node

`RecallAgentNode` (`agents/recall/node.py`) is the node only — no graph, no `langgraph` import,
same posture as `PlannerAgentNode` and `TestAgentNode`:

- `RecallAgentState` (`agents/recall/models/state.py`) is a plain `TypedDict`: required inputs
  `user_id`/`topic_id`, `NotRequired` `reference_date`, and the `recall_result` output (a
  `RecallPipelineResult` — the saved schedule is `recall_result.schedule`, with the
  recommendation it came from beside it). No `action` discriminator — the pipeline exposes
  exactly one operation; recording a revision or editing confidence are API-level flows
  ([recall-api.md](recall-api.md)), deliberately outside the node.
- `RecallAgentNode.__call__(state) -> dict` forwards the request fields to
  `RecallPipeline.run()` and returns the partial state update
  (`{"recall_result": ...}`). No business logic; `InsufficientRecallHistoryError` propagates
  unchanged.

Verified with the real pipeline/service/algorithms over fake repositories: the node returned
exactly the one `recall_result` key with the saved schedule (one commit); an omitted
`reference_date` fell through to the pipeline's today-default; and an empty history propagated
`InsufficientRecallHistoryError` with zero commits.

## Known gaps / next steps

- Nothing increments `missed_count` — the pipeline deliberately preserves it, and no flow yet
  detects "a scheduled date passed without a revision" (that's a time-based sweep, not a
  per-request computation).
- `revision_history` now has a writer — `POST /api/v1/recall/revisions` records a completed
  revision and immediately re-runs this pipeline (see [recall-api.md](recall-api.md)).
  `study_sessions` still has none, and the Study/Test Agent bridge remains open.
- Now wired into the API ([recall-api.md](recall-api.md): `POST /generate` and
  `POST /revisions`) and wrapped in a graph-ready node (`RecallAgentNode`, see above); no actual
  graph yet — `langgraph` is still not a dependency anywhere.
- Now also composed (unchanged, as a black box) by `RecallCalendarSyncService`
  (see [recall-calendar-integration.md](recall-calendar-integration.md)), which creates/updates a
  Google Calendar event from this pipeline's saved schedule after every run.
- `status` never changes from `pending` — the lifecycle vocabulary is still unowned.
