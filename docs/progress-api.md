# Progress Service — API

Four endpoints under `/api/v1/progress`, all requiring a Bearer token; the progress owner is
always the authenticated user (`user_id` comes from the token, never the request — the same
convention as the Recall API). Routes contain no business logic — each calls existing
services/repositories and maps exceptions to status codes.

## Endpoints

| Method | Path | Backs onto |
|---|---|---|
| GET | `/progress` | `IStudyProgressRepository.get_by_user` + `ITopicProgressRepository.list_by_user` directly — too simple a lookup for a service (Test Agent result-endpoint precedent). Returns `{overall, topics}` |
| POST | `/progress/study` | `ProgressPipeline.run()` — full workflow (see [progress-pipeline.md](progress-pipeline.md)); returns `201` with `{tracking, analytics}`, the post-save analytics |
| PATCH | `/progress/score` | Load → `dataclasses.replace(average_score=...)` → `ITopicProgressRepository.update` — sets the topic's rolling score only, every other field untouched (the exact `PATCH /recall/schedule/confidence` shape) |
| GET | `/progress/analytics` | `ProgressAnalyticsService.get_analytics()` (see [progress-analytics.md](progress-analytics.md)) |

Error mapping: unknown topic on score update → `404`; malformed input → `422` (schema bounds:
`study_hours >= 0`, `score` in `[0, 1]`, `topic_id` 1–255 chars; plus
`StudyTrackingService`'s own `ValueError` mapped to `422` for the case the schema can't catch —
a whitespace-only `topic_id` passes `min_length=1` but fails the service's strip-then-check
rule before anything is written).

## Design decisions

- **An untracked user gets `200` with an empty snapshot, not `404`** — `GET /progress` returns
  `{overall: null, topics: []}` and `GET /progress/analytics` returns truthful zeros/`None`.
  Rows are created lazily on first study, so their absence means "hasn't studied yet", not a
  bad request; the 404 precedent (Recall's `GET /schedule`) applies to lookups keyed by a
  client-supplied topic id, and these two are keyed only by the caller's identity.
- **Update Score requires the topic to have been studied first** (`404` otherwise) —
  `topic_progress` rows are created by study events; a score for a never-studied topic has no
  row to update, and creating one here would smuggle roll-up-creation logic into a route.
- **Update Score sets the rolling value, it does not average** — computing a true rolling
  average from test attempts/revision outcomes is the score-tracking aggregation stage
  ([progress-analytics.md](progress-analytics.md#design-decisions)), which remains unbuilt;
  this endpoint is the manual writer that makes analytics' score-derived fields live in the
  meantime. `study_progress.average_score` (the overall roll-up's score) stays untouched —
  aggregating topic scores upward is that same future stage's job.
- **No new services** — Update Study is one pipeline call; the other three are repository
  reads / a two-line replace-update, per the established "routes contain no business logic"
  rule.

## Layers

| Layer | Path |
|---|---|
| Routes | `backend/api/v1/routes/progress.py` |
| Schemas | `backend/api/v1/schemas/progress.py` (requests + responses beside the existing table mirrors; `StudySession` is reused from the recall schemas — one source of truth for the shared table) |
| Dependencies | `backend/api/v1/dependencies/progress.py` (`get_progress_pipeline` composes the full stack per request) |
| Registration | `backend/main.py` |

## Verified behavior

Driven end-to-end through the real app (`httpx.AsyncClient` on ASGI transport, zero dependency
overrides, real JWT auth) against the **live Postgres container**: all four endpoints return
`403` without a token; an untracked user got the empty snapshot and zeroed analytics; two
`POST /study` calls returned `201` with tracking + post-save analytics
(`overall_completion` 1.0 then 0.5, hours accumulating); `PATCH /score` set `average_score`
to 0.9 with completion/hours untouched and returned `404` for an unknown topic; after scoring
both topics, `GET /analytics` returned strong `["8.1 Liberalism"]`, weak
`["2.2 Essential Elements of State"]`, average 0.6, and `GET /progress` showed both rows at
4.5 total hours; negative hours, out-of-range score, and a whitespace-only topic all returned
`422`; SQL confirmed exactly 2 `study_sessions` / 2 `topic_progress` / 1 `study_progress` rows;
cleanup cascade-deleted everything.

## Known gaps / next steps

- No `daily_statistics` endpoint — the table still has no writer or reader beyond its
  repository.
- Score updates are per-topic manual reports — nothing rolls test attempts or revision
  outcomes into scores automatically, and `study_progress.average_score` is never populated
  (both belong to the score-tracking aggregation stage).
- `GET /progress` returns all topic rows unpaginated — fine at chapter-label scale; would need
  `limit`/`offset` (the documents-list precedent) if topics ever number in the hundreds.
- No cross-user access is possible by construction (every query keys on the caller's id), so
  unlike the Test/Planner endpoints there is no ownership gap to close.
