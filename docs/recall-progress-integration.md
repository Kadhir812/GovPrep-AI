# Recall Agent ↔ Progress Integration

After a recall schedule is (re)generated, get-or-creates the `(user, topic)` `topic_progress` row
and sets its `average_score` to the schedule's rolling accuracy. Composes two already-built,
mutually-unaware stages — `RecallPipeline` ([recall-pipeline.md](recall-pipeline.md)) and
`ITopicProgressRepository` ([progress-database.md](progress-database.md)) — the same
composition-lives-in-one-place pattern as `TestProgressSyncService`
([test-progress-integration.md](test-progress-integration.md)) and
`PlannerCalendarSyncService`/`RecallCalendarSyncService`
([planner-calendar-integration.md](planner-calendar-integration.md),
[recall-calendar-integration.md](recall-calendar-integration.md)), all siblings in
`agents/orchestrator/`. This is the Recall half of the "score-tracking is unbuilt" gap
[progress-analytics.md](progress-analytics.md) documents — `TestProgressSyncService` already
closed the Test Agent half.

## Workflow

```
sync(recall_result)
  -> read recall_result.schedule                      unchanged - see recall-pipeline.md
  -> ITopicProgressRepository.get_by_user_and_topic(schedule.user_id, schedule.topic_id)
       no row  -> .create(topic_id=schedule.topic_id, average_score=schedule.accuracy)  (created=True)
       has row -> .update(dataclasses.replace(existing, average_score=schedule.accuracy)) (created=False)
  -> RecallProgressSyncResult{recall_result, topic_progress, created}
```

Takes an already-computed `RecallPipelineResult`, not `(user_id, topic_id)` — same "do not
calculate recall" posture `RecallCalendarSyncService` already has: never imports `RecallService`,
`ForgettingTrendService`, or `RecallIntervalCalculator` directly.

## No scale conversion needed (unlike the Test Agent bridge)

`TestProgressSyncService` had to divide `EvaluationResult.percentage` (`[0, 100]`) by 100 before
writing `average_score` (`[0, 1]`). `RecallScheduleRecord.accuracy` is already `[0, 1]` — the
rolling `1 - forgetting_score` value `RecallPipeline.run()` computes — the same scale
`ProgressAnalyticsService`'s 0.8/0.5 strong/weak thresholds use. Checked and passed through
unchanged, not assumed correct because both happen to be `float`.

## Not a rolling average

`average_score` is **overwritten** with this run's accuracy, not blended with prior values — the
same "caller decides the value, this just sets it" contract `PATCH /progress/score` and
`TestProgressSyncService` already have.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Orchestrator | `backend/agents/orchestrator/recall_progress_sync_service.py` | `RecallProgressSyncService.sync()` |
| Result entity | `backend/domain/entities/recall_progress_sync_result.py` | `RecallProgressSyncResult` |

## Recall Graph (`graphs/recall_graph.py`)

`build_recall_graph(recall_pipeline, recall_progress_sync_service, recall_calendar_sync_service)`
compiles `START -> recall_service -> progress_update -> calendar_sync -> END` over the shared
`GraphState` (`graphs/state.py`):

- `recall_service`: `RecallPipeline.run()` — unchanged.
- `progress_update`: this file's `RecallProgressSyncService.sync()` — the new bridge.
- `calendar_sync`: `RecallCalendarSyncService.sync_event()` (see
  [recall-calendar-integration.md](recall-calendar-integration.md)) — the sync-only half of
  `generate_and_sync()`, split out specifically so this node can create/update the revision
  calendar event from `recall_service`'s already-computed result without running
  `RecallPipeline.run()` a second time. `generate_and_sync()` itself is untouched and still used
  by `POST /calendar/sync/recall`.

Each node overwrites `state["response"]` with its own result for the next node to read
(`RecallPipelineResult` → `RecallProgressSyncResult` → `RecallCalendarSyncResult`); the
`calendar_sync` node reads `state["response"].recall_result` to get back to the original pipeline
result it needs. Request fields that don't fit `query`/`response` (`topic_id`/`reference_date`)
travel in `state["metadata"]`. No business logic of its own — same posture as
`graphs/study_graph.py`/`graphs/planner_graph.py`/`graphs/test_graph.py`.

Now wired to `POST /api/v1/orchestrator/query` (see [orchestrator-api.md](orchestrator-api.md)) —
its own live-server verification found `reference_date` arrives as a plain JSON string over real
HTTP, not a `date`; `call_recall_service` now runs it through the same `_coerce_date` helper
pattern `graphs/planner_graph.py` uses before calling `RecallPipeline.run()`. Mechanical
JSON-boundary type reconstruction, not a new business decision.

## Verified behavior

Against fake repositories/pipelines (no live Postgres in this session): a first `sync()` call for
a never-tracked `(user, topic)` created a `topic_progress` row with `average_score` equal to the
schedule's `accuracy` unchanged (`0.72 -> 0.72`, no conversion); a second call for the same pair
overwrote the existing row's `average_score` in place (`0.55`, same row id, `created=False`). The
full graph, run against fakes for all three services, called `RecallPipeline.run()` with the
metadata's topic_id, passed its result into `RecallProgressSyncService.sync()`, and passed the
same underlying `recall_result` (recovered from the progress-sync result) into
`RecallCalendarSyncService.sync_event()` — confirming `RecallPipeline.run()` was called exactly
once for the whole graph, not once per node.

## Known gaps / next steps

- No API route — `RecallProgressSyncService` and the Recall Graph are library-level only, same
  posture `GoogleCalendarService` had before `calendar-api.md` wired it in.
- Same topic-id caveat as the Test Agent bridge — if Recall's `topic_id` doesn't exactly match a
  `topic_id` used elsewhere (Study/Test/manual `PATCH /progress/score`), this creates a distinct
  `topic_progress` row rather than merging into an existing one.
- Still not a rolling average — see "Not a rolling average" above. If both the Test and Recall
  bridges run for the same topic, whichever ran most recently wins; nothing blends the two
  signals.
