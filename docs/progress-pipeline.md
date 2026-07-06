# Progress Service — Pipeline

Wires the Progress Service's two stages into one workflow: Receive Update → Update Progress →
Calculate Analytics → Save → Return Analytics. Everything is reused — `StudyTrackingService`
([study-tracking-service.md](study-tracking-service.md)) and `ProgressAnalyticsService`
([progress-analytics.md](progress-analytics.md)); this class only sequences them, the same
"purely sequential method calls, no LangGraph" shape as every other pipeline in this codebase.
**No API**, per scope.

## Workflow

```
run(user_id, topic_id, study_hours, completed=False, studied_at=None)
  -> Update Progress + Save
        = StudyTrackingService.record_study()     (one call, one IUnitOfWork transaction)
  -> Calculate Analytics
        = ProgressAnalyticsService.get_analytics() (read-only, post-save state)
  -> ProgressPipelineResult{tracking, analytics}
```

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Pipeline | `backend/services/progress/progress_pipeline.py` | `ProgressPipeline` — the workflow above |
| Result entity | `backend/domain/entities/progress_pipeline_result.py` | `ProgressPipelineResult` — analytics + the tracking result it came from |

Lives in `services/progress/`, not `agents/` — the architecture spec defines Progress as a
*service* (same placement reasoning as `StudyTrackingService`). Both collaborators are injected
as concrete classes, like `RecallService`'s algorithms: neither has a domain interface, and the
pipeline adds none — there's no swappable-strategy seam here, just sequencing.

## Two deliberate deviations from the workflow drawing

- **Update Progress and Save are one call, not two** — `record_study()` already appends the
  `study_sessions` row and rolls it into `topic_progress`/`study_progress` inside one
  `IUnitOfWork` transaction; splitting them in the pipeline would re-open its transaction
  boundary or duplicate its logic. Same reasoning as `TestPipeline`'s combined evaluate+store
  and `PlannerPipeline`'s combined generate+save.
- **Calculate Analytics runs *after* the save**, not between Update and Save as drawn —
  analytics is a read-only snapshot of the roll-up tables (`ProgressAnalyticsService` performs
  no writes), so reading before the save would return pre-update numbers and make the returned
  analytics lie about the very event this run just recorded. Running it after the commit means
  "Return Analytics" reports the state a caller would see on their next read.

## Validation and failure behavior

There is no pipeline-level validator: `record_study()`'s own rules (blank `topic_id` / negative
`study_hours` raise `ValueError` before anything is written) propagate unchanged — no second
competing definition of a valid update, the same single-source-of-validation reasoning as
`CreatePlanRequest` deferring entirely to `PlanInputValidator`. A failure inside `record_study()`
rolls its whole transaction back (session row and both roll-ups together, per
[study-tracking-service.md](study-tracking-service.md)); the pipeline never reaches analytics.

## `ProgressPipelineResult` shape

`analytics` is the headline result (what the workflow returns); `tracking` rides alongside so a
caller can also show "recorded session X; chapter now at Y" without re-reading the tables — the
same result-with-its-derivation shape as `TestPipelineResult{evaluation, analytics}` and
`RecallPipelineResult{recommendation, schedule}`.

## LangGraph node

`ProgressAgentNode` (`agents/progress/node.py`) is the node only — no graph, no `langgraph`
import, same posture as `PlannerAgentNode`, `TestAgentNode`, and `RecallAgentNode`: shaped to
drop into a future graph with zero changes. The node lives under `agents/` (where every node
lives, and where a future graph will look for them) while the pipeline it wraps stays in
`services/progress/` — the node is the graph-facing wrapper, not a relocation of the service.

- `ProgressAgentState` (`agents/progress/models/state.py`) is a plain `TypedDict`: required
  inputs `user_id`/`topic_id`/`study_hours`, `NotRequired` `completed`/`studied_at`, and the
  `progress_result` output (a `ProgressPipelineResult` — the analytics snapshot is
  `progress_result.analytics`, with the tracking result it came from beside it). No `action`
  discriminator — the pipeline exposes exactly one operation; reading progress, setting a
  topic's score, or reading analytics alone are API-level flows
  ([progress-api.md](progress-api.md)), deliberately outside the node.
- `ProgressAgentNode.__call__(state) -> dict` forwards the state's request fields to
  `ProgressPipeline.run()` and returns a **partial state update**
  (`{"progress_result": ...}`) — the standard LangGraph updated-keys-only node contract. No
  business logic: `StudyTrackingService`'s `ValueError` propagates unchanged.

Verified with the real pipeline (real `StudyTrackingService` + `ProgressAnalyticsService`) over
fake repositories: a minimal state returned exactly the one `progress_result` key with post-save
analytics (one commit), omitted `completed`/`studied_at` fell through to the pipeline's
defaults; a full state honored an explicit `completed=True` and a backfilled `studied_at`; and
a blank topic propagated `ValueError` through the node unchanged with zero new commits or rows.

## Verified behavior

With the **real services over fake repositories/unit-of-work** (no Postgres): a first
completed-chapter update returned analytics reflecting the just-saved state
(`overall_completion=1.0`, hours 3.5, exactly one commit); a second topic dropped completion to
0.5 with hours accumulated to 4.5; a simulated score-tracking write flowed through the
pipeline's analytics (`strong_topics`/`average_score` populated); blank-topic and negative-hours
updates raised `ValueError` with zero new commits and zero new rows.

End-to-end against the **live Postgres container** (real repositories +
`SqlAlchemyUnitOfWork`): two pipeline runs persisted exactly 2 `study_sessions` /
2 `topic_progress` / 1 `study_progress` rows (confirmed by SQL) and returned
`overall_completion=0.5`, `study_hours=4.5`, both subjects in repository topic order, and
`average_score=None` (nothing scores topics yet — truthfully reported); an invalid update raised
`ValueError` with no new rows; cleanup cascade-deleted everything.

## Known gaps / next steps

- Now wired into the API: `POST /api/v1/progress/study` runs this pipeline, with `user_id`
  from the authenticated user (see [progress-api.md](progress-api.md)).
- Now wrapped in a graph-ready node (`ProgressAgentNode`, see above); no actual graph yet —
  `langgraph` is still not a dependency anywhere.
- `daily_statistics` is still not updated by any stage in this flow (unchanged from
  [study-tracking-service.md](study-tracking-service.md#known-gaps--next-steps)).
- Analytics' score-derived fields (`average_score`, `strong_topics`, `weak_topics`) remain
  structurally correct but empty in production until the score-tracking stage populates
  `topic_progress.average_score` (see [progress-analytics.md](progress-analytics.md)).
