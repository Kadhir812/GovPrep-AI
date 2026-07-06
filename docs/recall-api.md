# Recall Agent — API

Four endpoints under `/api/v1/recall`, all requiring a Bearer token; the topic owner is always
the authenticated user (`user_id` comes from the token, never the request). Routes contain no
business logic — each calls existing services/repositories and maps exceptions to status codes.

## Endpoints

| Method | Path | Backs onto |
|---|---|---|
| POST | `/recall/generate` | `RecallPipeline.run()` — full workflow, returns `{recommendation, schedule}` (see [recall-pipeline.md](recall-pipeline.md)) |
| GET | `/recall/schedule?topic_id=...` | `IRecallScheduleRepository.get_by_user_and_topic` directly — too simple a lookup for a service (Test Agent result-endpoint precedent) |
| PATCH | `/recall/schedule/confidence` | Load → `dataclasses.replace(confidence=...)` → `IRecallScheduleRepository.update` — sets the rolling self-reported confidence only, every other field untouched |
| POST | `/recall/revisions` | Mark Revision Complete: `IRevisionHistoryRepository.create` + `RecallPipeline.run()` — records the outcome, then immediately reschedules from it |

Error mapping: `InsufficientRecallHistoryError` → `404` (generating for a topic with no revision
history); missing schedule row → `404`; out-of-range `accuracy`/`confidence` or blank `topic_id`
→ `422` from the schema bounds ([recall-database.md](recall-database.md#pydantic-schemas) — the
request/response models live in the same `api/v1/schemas/recall.py`).

## Why Mark Revision Complete also reschedules

`POST /revisions` appends the `revision_history` row (the first flow that writes one — this
closed that known gap) and then runs the recall pipeline in the same request session: the
pipeline's history load sees the row just flushed, and its commit persists both together. The
alternative — record only, schedule stale until someone calls `/generate` — would make the
schedule silently wrong after every revision. `revised_at` is set by the database (`now()`);
revisions are recorded as they happen, not backdated.

`interval` note: a revision completed *today* anchors the next gap at
`days_since_last_revision = 0` → minimum growth from a 1-day anchor. Intervals stretch as the
history deepens and gaps lengthen — see
[recall-algorithm.md](recall-algorithm.md#design-decisions).

## Layers

| Layer | Path |
|---|---|
| Routes | `backend/api/v1/routes/recall.py` |
| Schemas | `backend/api/v1/schemas/recall.py` (requests + responses beside the existing table mirrors) |
| Dependencies | `backend/api/v1/dependencies/recall.py` (`get_recall_pipeline` composes the full stack per request) |
| New repository method | `IRevisionHistoryRepository.create` / `SqlAlchemyRevisionHistoryRepository.create` |

## Verified behavior

Driven end-to-end through the real app (`httpx.AsyncClient`, zero dependency overrides, real JWT
auth) against the **live Postgres container**: all four endpoints return `403` without a token;
get/generate on an unknown topic return `404`; the first `POST /revisions` returned `201` with
the revision, a `stable` trend (single data point), and a newly created schedule row; the second
(better) revision updated the **same** row — trend `improving`, confidence rolled to the new
self-report; `GET /schedule` returned the persisted row byte-identical; `PATCH confidence`
changed only `confidence` (`next_revision` untouched) and 404'd on an unknown topic;
`POST /generate` recomputed successfully; out-of-range accuracy/confidence and blank topic ids
were rejected `422`; and Postgres held exactly 2 revision rows and 1 schedule row at the end.
Test data cascade-deleted.

## Known gaps / next steps

- No ownership beyond the token: schedules are strictly per-user by construction here (every
  query keys on the caller's id), so unlike the Test/Planner endpoints there is no
  cross-user-read gap.
- No "what's due today" listing — `GET /schedule` is single-topic; a due-list needs the
  `next_revision <= today` query its index anticipates.
- Nothing increments `missed_count` and `status` never leaves `pending` — unchanged from
  [recall-pipeline.md](recall-pipeline.md#known-gaps--next-steps).
- `study_sessions` now has both a service-level writer (`StudyTrackingService`, see
  [study-tracking-service.md](study-tracking-service.md)) and an "I studied this" endpoint —
  `POST /api/v1/progress/study` (see [progress-api.md](progress-api.md)).
