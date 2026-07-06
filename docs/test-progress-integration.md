# Test Agent ↔ Progress Integration

After a test attempt is evaluated, get-or-creates the `(user, chapter)` `topic_progress` row and
sets its `average_score` to that attempt's score. Composes two already-built, mutually-unaware
stages — `TestPipeline` ([test-agent.md](test-agent.md)) and `ITopicProgressRepository`
([progress-database.md](progress-database.md)) — the same composition-lives-in-one-place pattern
as `PlannerCalendarSyncService`/`RecallCalendarSyncService`
([planner-calendar-integration.md](planner-calendar-integration.md),
[recall-calendar-integration.md](recall-calendar-integration.md)), this class's siblings in
`agents/orchestrator/`. Closes a gap [progress-analytics.md](progress-analytics.md) has
documented since it was written: `average_score`'s only writer was the manual
`PATCH /progress/score` route — nothing rolled Test Agent scores into it automatically.

## Workflow

```
sync(user_id, chapter, evaluation)
  -> ITopicProgressRepository.get_by_user_and_topic(user_id, chapter)
       no row  -> .create(topic_id=chapter, average_score=evaluation.percentage / 100)  (created=True)
       has row -> .update(dataclasses.replace(existing, average_score=.../100))          (created=False)
  -> TestProgressSyncResult{evaluation, topic_progress, created}
```

Uses the test's `chapter` as `topic_id` — the same opaque-string convention Recall/Progress
already use for topic ids (no shared `topics` table resolves one from the other).

## Scale conversion

`EvaluationResult.percentage` ([test-agent.md](test-agent.md)) is `[0, 100]`, but
`topic_progress.average_score` is `[0, 1]` — `ProgressAnalyticsService` thresholds strong/weak
topics at `0.8`/`0.5` on that fraction scale ([progress-analytics.md](progress-analytics.md)).
This class divides by 100 once, here, so the two agents' differing scales never leak into each
other. This was caught and fixed during this task's own verification, not assumed correct because
the types happened to both be `float`.

## Not a rolling average

`average_score` is **overwritten** with this attempt's score, not blended with prior ones — the
same "caller decides the value, this just sets it" contract `PATCH /progress/score` already has.
A true weighted rolling average over test history remains an open gap, not solved here.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Orchestrator | `backend/agents/orchestrator/test_progress_sync_service.py` | `TestProgressSyncService.sync()` |
| Result entity | `backend/domain/entities/test_progress_sync_result.py` | `TestProgressSyncResult` |

## Test Graph (`graphs/test_graph.py`)

`build_test_graph(test_pipeline, test_progress_sync_service)` compiles
`START -> generate_test -> evaluate -> progress_update -> END` over the shared `GraphState`
(`graphs/state.py`):

- `generate_test`: `TestPipeline.generate_test()` — unchanged.
- `evaluate`: `TestPipeline.submit()` — Evaluate + Store Results + Generate Analytics in one call,
  unchanged (`TestPipeline`'s own docstring already explains why those three don't split further).
- `progress_update`: this file's `TestProgressSyncService.sync()` — the new bridge.

Each node overwrites `state["response"]` with its own result for the next node to read
(`GeneratedTest` → `TestPipelineResult` → `TestProgressSyncResult`); request fields that don't
fit `query`/`response` (`chapter`/`subject`/`difficulty`/`question_count` for generation,
`student_answers` for submission) travel in `state["metadata"]`. No business logic of its own —
same posture as `graphs/study_graph.py`/`graphs/planner_graph.py`.

Now wired to `POST /api/v1/orchestrator/query` (see [orchestrator-api.md](orchestrator-api.md)) —
its own live-server verification found `metadata["student_answers"]` arrives as a list of plain
`{"question_id": ..., "answer_text": ...}` dicts over real HTTP, not `StudentAnswer` instances;
`call_evaluate` now reconstructs them via a small `_coerce_student_answers` helper before calling
`TestPipeline.submit()`. Mechanical JSON-boundary type reconstruction, not a new business
decision - already-constructed `StudentAnswer` instances pass through unchanged.

## Verified behavior

Against fake repositories/pipelines (no live Postgres in this session): a first `sync()` call for
a never-tracked `(user, chapter)` created a `topic_progress` row with `average_score` equal to
the attempt's `percentage / 100` (`60.0 -> 0.6`); a second call for the same pair overwrote the
existing row's `average_score` in place (`80.0 -> 0.8`, same row id, `created=False`). The full
graph, run against fakes for `TestPipeline`/`TestProgressSyncService`, called `generate_test` with
the metadata's chapter/subject/difficulty/question_count, called `submit` with the generated
test's id and the metadata's student_answers, and called `sync` with the metadata's chapter and
the evaluation from `submit`'s result — confirming the wiring end-to-end without exercising the
real database.

## Known gaps / next steps

- No API route — `TestProgressSyncService` and the Test Graph are library-level only, same
  posture `GoogleCalendarService` had before `calendar-api.md` wired it in.
- Chapter, not a resolved topic id — if a test's `chapter` string doesn't exactly match a
  `topic_id` used elsewhere (Study/Recall/manual `PATCH /progress/score`), the bridge silently
  creates a distinct `topic_progress` row rather than merging into an existing one. Same
  opaque-string-convention risk the rest of the codebase already accepts for `topic_id`.
- No idempotency guard — calling `sync()` twice for the same attempt overwrites `average_score`
  with the same value harmlessly, but there's nothing that ties a sync to "this specific
  attempt_id already synced" the way `recall_calendar_events` ties a Google event to a topic.
- Still not a rolling average — see "Not a rolling average" above.
