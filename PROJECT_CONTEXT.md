# Project Context

> **Note on provenance**: no `CLAUDE.md` files exist anywhere in this repository (verified by
> search). This document consolidates the project's actual documentation instead —
> `skills/architecture.md` + `skills/softwarearchitect.md` (founding spec/conventions) and all 49
> files under `docs/*.md` (one per implemented stage, each with its own "Verified behavior" and
> "Known gaps" sections this file compresses). Read a `docs/<name>.md` file directly when you need
> full detail on one stage; this file is the fast-orientation index. **The Frontend section is the
> one exception** — there is no `docs/frontend*.md`, so it was written by reading
> `frontend/src/` directly (2026-07-06) rather than compressing an existing doc; re-verify it
> against the code if it's been a while. `.git/` in this repo is present but empty (no commits),
> so there's no history to cross-check dates or authorship against. Four docs were added in a
> later session covering retrieval-quality work not reflected in the file count above at the time
> it was written: `docs/metadata-filtering.md`, `docs/query-expansion.md`,
> `docs/bm25-caching.md`, `docs/retrieval-evaluation.md` — plus `docs/study-agent.md`,
> `docs/hybrid-retrieval.md`, `docs/retrieval-reranker.md`, and `docs/citation-generator.md` were
> updated in place.

## Session delta 2026-07-11 (Study Modes)

Phase 2 Module 1 shipped: `Intent` extended 4 → 8 members, adding the 7 required study modes
(Explain/Simplify/Compare/Examples/Key Points/Short Notes/Revision Notes; `Summarize` kept as an
8th non-required intent) purely via new keyword rules (`keyword_rules.py`) + new
`INTENT_INSTRUCTIONS` entries (`templates.py`) — zero changes to `StudyAgentPipeline`,
`AgenticRagRetrieval`, `FilterBuilder`, routes, schemas, or the graph layer, since none of them
branch on the specific intent value. Full design + the one real keyword-collision bug found and
fixed (`"notes on"` substring-colliding with `"revision notes on X"`) in
[docs/study-modes.md](docs/study-modes.md). Backend test count: 364 (was 323).

## Session delta 2026-07-10 (read this before the sections below)

A full ingestion/retrieval upgrade shipped after most of this file was written — summary with
per-feature detail links in
[sessions/session-2026-07-10-ingestion-upgrade.md](sessions/session-2026-07-10-ingestion-upgrade.md):
multi-book + subject filtering on the Study page (`MetadataFilter.is_in`, `GET /study/subjects`),
subject metadata at ingestion (filename + divider detection, `rag/structuring/subject_rules.py`),
table-aware ingestion (Docling→Camelot, `content_type="table"` chunks,
`rag/parsing/tables/`), an admin re-index endpoint + button (`POST /documents/{id}/reindex`,
atomic swap + healing, `docs/reindex.md`), diff-detection embedding reuse (`embed_text_hash`
fingerprints), and live stage-level ingestion progress (`stage`/`detail` on the progress
endpoint). All three ingested books are on the new pipeline (3,341 chunks, 476 table chunks,
100% subject-tagged + fingerprinted). Backend now has **320 unit tests** (the "no tests" gap
below is stale). New/updated docs: `subject-metadata.md`, `table-ingestion.md`, `reindex.md`,
`metadata-filtering.md`, `study-agent.md`, `knowledge-base-api.md`. New deps: `docling`,
`camelot-py[base]` (guarded imports — missing libs degrade gracefully). New settings:
`TABLE_EXTRACTION_ENABLED`. Known-stale claims below this line: chunk counts, "no tests",
"delete admin-only" (delete is auth-only; **re-index** is the admin-gated one; the sole user
account was promoted to admin).

## What this is

An AI-powered exam-preparation platform for Tamil Nadu Samacheer Kalvi textbooks (e.g. Class 11
Political Science). Multi-agent architecture: Planner, Study, Test, and Recall agents, a Progress
service, and Google Calendar/Notion MCP integrations, all backed by a RAG knowledge base.

**Stack**: FastAPI (async) + PostgreSQL (SQLAlchemy async + Alembic) + ChromaDB (embedded) +
OpenAI (embeddings + chat), Python 3.12. Frontend is React 19 + Vite 8 + TypeScript + Tailwind 4
(`frontend/src/`) — **now fully implemented**, one page per backend agent/service (see Frontend
section below). AI orchestration is
specced as LangGraph/LangChain; `langgraph` is now a real dependency (`backend/graphs/`) — each
agent still ships its own `TypedDict` state + node wrapper under `agents/*/` (used by the FastAPI
routes, wired by plain sequential pipeline classes, unchanged), but a **separate, real graph
layer** now exists under `backend/graphs/` on the shared `GraphState`: `study_graph.py`/
`planner_graph.py`/`test_graph.py`/`recall_graph.py` (one per agent, reusing each agent's existing
pipeline/services) plus `orchestrator_graph.py` (routes a request to one of the four by
`state["agent"]`). This graph layer is now wired to the app: `POST /api/v1/orchestrator/query`
(`docs/orchestrator-api.md`) builds it from real dependencies and calls `ainvoke()` — the only
route that does; every other endpoint still calls pipelines/services directly, unchanged.

## Founding conventions (from `skills/softwarearchitect.md`)

Clean architecture, strictly layered: **routes → services/agents → domain interfaces ← repositories
→ models**. Services/agents never import SQLAlchemy or FastAPI directly (unit-testable with fake
repositories). Typed code, env-var config, small functions, no placeholders, ask before adding
dependencies (in practice: add them but document why in the stage's doc). Never rewrite existing
files unless asked.

Enforced everywhere in practice:
- DB: UUID PKs, indexed `ondelete="CASCADE"` FKs, `DateTime(timezone=True)` with
  `server_default=func.now()` (+`onupdate` for `updated_at`), JSONB for algorithm-owned payloads,
  `String(50)` status columns (never Postgres enums), **no `relationship()`** anywhere.
- Append-only event logs (`study_sessions`, `revision_history`, `plan_status`) vs. mutable
  current-state rows (`recall_schedule`, `study_progress`, `topic_progress`) — same split
  everywhere it applies.
- One-row-per-key tables enforced by unique constraints, updated via whole-record
  `update(record)` (load → `dataclasses.replace()` → pass back), never per-field setters.
- Honesty over fabrication: `None`/zero/empty is reported when that's the truth (e.g.
  `average_score=None` until scored, `confidence=0.0` on insufficient evidence) rather than a
  fabricated placeholder value.
- `rag/*` modules are dependency-free (no DB, no FastAPI); anything needing Postgres lives in
  `services/`, `agents/`, or `mcp/`.
- Every stage's doc records **verified behavior** (often against a live Postgres container) and an
  honest **known gaps** list — treat those gaps as still open unless a later doc says otherwise.

## Module map (what's built, by subsystem)

### Auth (`docs/authentication.md`)
JWT access/refresh + RBAC (`student`/`admin`). `AuthService` (register/login/refresh/logout),
`require_role()` dependency factory. Tables: `users`, `refresh_tokens`.

### Knowledge Base / RAG ingestion (upload → query-ready)
Sequential stages, each documented separately, wired by `DocumentIngestionPipeline`
(`docs/ingestion-pipeline.md`):
1. **File upload** (`docs/file-upload.md`) — dedup by SHA256, disk write, `documents` row created
   before disk write (so DB rollback = no orphan).
2. **Parsing** (`docs/document-parsing.md`) — PyMuPDF (PDF)/TXT/Markdown → `ParsedDocument`, text
   cleaning (strip InDesign/QR/page-number artifacts, dehyphenate, remove repeated headers).
3. **Structuring** (`docs/document-structuring.md`) — heading-hierarchy sections
   (`unit`/`section`/`heading`), content-type classification (concept/exercise/glossary/front_matter).
4. **Metadata extraction** (`docs/metadata-extraction.md`) — title/language/page_count/created_at.
5. **Chunking** (`docs/document-chunking.md`) — `RecursiveChunker`, section-first, 400/60/512/120
   token budgets (target/overlap/max/min), coalesces tiny pieces.
6. **Embeddings** (`docs/embedding-service.md`) — `OpenAIEmbeddingService`
   (`text-embedding-3-large`, 1024 dims), batching + retry + in-memory cache; contextual embedding
   (`apply_contextual_embedding`) exists but **isn't wired into the ingestion pipeline** (needs
   `BookMetadata` the upload endpoint doesn't accept yet).
7. **Vector storage** (`docs/vector-storage.md`) — `ChromaVectorStore` (embedded Chroma,
   `storage/chroma/`), insert/update/delete only.
8. **Metadata storage** (`docs/metadata-storage.md`) — `documents`/`chunks` tables, typed structural
   columns (not JSON blobs).

Ingestion runs as a `BackgroundTasks` job after `POST /documents/upload` returns `201`
(`pending → processing → completed/failed`); compensating Chroma cleanup on a post-vector-insert
Postgres failure.

### Knowledge Base API (`docs/knowledge-base-api.md`)
`GET /documents` (paginated), `GET /documents/{id}`, `GET /documents/{id}/progress`
(status-mapped %, not a real step counter), `DELETE /documents/{id}` (admin-only; Postgres commits
before best-effort Chroma/disk cleanup). **No retrieval endpoints** — deliberate.

### RAG query stages (all library-level until agents wired them; no direct API route)
- **Query processing** (`docs/query-processing.md`) — normalize, expand abbreviations (`FR`,
  `DPSP`), extract keywords (keeps "state"/"list" as keywords — subject-matter words here).
- **Query expansion** (`docs/query-expansion.md`, new) — `QueryExpander`, deterministic keyword-table
  term expansion (State → government/population/territory/...), no LLM. Broadens the dense
  embedding text and BM25 keywords only, inside `RagRetrievalService.retrieve()` — the caller's
  own `ProcessedQuery` is never mutated, and reranking still runs on the original, unexpanded
  query. Toggle: `Settings.retrieval_query_expansion_enabled` (default on).
- **Metadata-aware retrieval** (`docs/metadata-filtering.md`, new) — `MetadataFilter` (AND-of-equality,
  backend-independent) threaded through `IVectorIndex`/`IKeywordIndex`/`IRetriever`/
  `IRagRetrievalPipeline` (`metadata_filter=None` default, fully backward compatible); `ChromaVectorIndex`
  translates it to Chroma's native `where`, `BM25Index` applies it as a Python predicate. `FilterBuilder`
  (Study Agent only) derives a `content_type` filter from intent + glossary/exercise keyword
  detection — the only thing allowed to construct a `MetadataFilter`. Toggle:
  `Settings.retrieval_metadata_filtering_enabled` (default on; swaps in a no-op `NullFilterBuilder`
  when off).
- **Hybrid retrieval** (`docs/hybrid-retrieval.md`) — Chroma vector search + `rank_bm25` keyword
  search, fused via Reciprocal Rank Fusion (`rrf_k=60`, configurable via `Settings.retrieval_rrf_k`).
  Immediately after fusion, an additive **structural relevance boost** (heading/section/unit
  Jaccard overlap, most-specific-field-precedence, no subject-specific keywords) promotes chunks
  whose title echoes the query before the `top_k` cut. BM25 corpus is now a **process-level cache**
  (`bm25_index_cache.py`, `docs/bm25-caching.md`, new) reused while the collection's chunk count is
  unchanged — was rebuilt from a full Chroma scan on every request; measured 18–51x speedup.
- **Reranking** (`docs/retrieval-reranker.md`) — `BM25Reranker`, second narrower BM25 pass over
  just the candidate pool; drops zero-score chunks (bug found/fixed via `rag-pipeline.md`'s
  end-to-end test). A second bug fixed since: when *every* candidate has zero keyword overlap with
  the query (a genuine vector-only match), it now falls back to the incoming `HybridRetriever`
  order instead of silently returning `[]`.
- **Prompt building** (`docs/prompt-builder.md`) — citation markers `[1]`/`[2]`, grounding +
  no-context instructions.
- **Answer generation** (`docs/answer-generator.md`) — `OpenAIAnswerGenerator`, structured outputs
  (`sufficient_evidence`, `citations_used`), empty-context pre-flight short-circuit (no API call).
  The Study Agent's own prompt instructions (`agents/study/prompting/templates.py`, not this
  generic module) were tuned for TNPSC exam prep: prefer textbook wording over paraphrase, preserve
  definitions, don't over-summarize, combine chunks only when necessary — verified as instructions
  sent to the model, not model output (no live LLM call in this codebase's test suite).
- **Citations** (`docs/citation-generator.md`) — deterministic per-chunk citation list (distinct
  from the LLM's self-reported `citations_used`). Now renders a `Book -> Unit -> Section -> Pages`
  hierarchy (`SourceCitation.unit`, new field) instead of the raw normalized metadata string.
- **Retrieval evaluation** (`docs/retrieval-evaluation.md`, new) — `RetrievalEvaluator` runs a
  labeled benchmark question set through the real `IRagRetrievalPipeline` and reports Recall@5/@10,
  MRR, nDCG, latency, content-type/chunk-source distribution; `scripts/retrieval_eval/run_benchmark.py`
  CLI writes a JSON+Markdown report every run.
- **`RagPipeline`** (`docs/rag-pipeline.md`) — composes all of the above; retrieval half extracted
  into `RagRetrievalService` (shared by Study + Test Agents). Not itself wired to any route.

### Study Agent (`docs/study-agent.md`, `docs/study-agent-state.md`)
`POST /api/v1/study/query` — **no auth** (deliberate). Intent detection is now a **weighted rule
engine** (`IntentPrediction{intent, confidence}` — every matching keyword/phrase rule adds its
weight, highest score wins, ties broken by rule-priority order; `classify()` still exists as a
one-line wrapper for backward compatibility), not first-match-wins; agentic RAG (retrieval-only, no
answer generation baked in) now also builds a `MetadataFilter` via `FilterBuilder` before
retrieving (see metadata-filtering above), intent-aware prompts (tuned for TNPSC exam prep: prefer
textbook wording, preserve definitions, don't over-summarize), grounded answer + confidence score
(0 on insufficient evidence, else fused retrieval score of cited chunks). `StudyAgentState`
TypedDict exists but pipeline stages pass plain values, not the state object yet.

### Test Agent (`docs/test-agent.md`) — code under `agents/testmc/` (renamed from `test/` to avoid
pytest collection issues)
MCQ generation (structured outputs, malformed Qs dropped not stored), deterministic grading
(`strip().casefold()` match), analytics (weak <50%/strong ≥80% topic buckets, difficulty
breakdown). Two-phase `TestPipeline` (`generate_test()` / `submit()` — genuinely separate calls,
not one). Tables: `tests`, `questions` (+`topic`/`difficulty` added later),
`test_attempts`, `answers`, `scores`. 4 endpoints under `/api/v1/tests`. **No ownership check** on
result/analytics endpoints (any authed user can read any attempt by id).

### Planner Agent (`docs/planner-agent.md`)
Deterministic `StudyPlanGenerator` (5 study days + 1 revision + 1 mock per week, round-robin
subjects). `PlannerService.create_plan()` → draft; `ApprovalService` owns
`draft→active`/`draft→rejected`/`regenerate` (active plans are locked). Tables: `study_plans`,
`monthly_plans`, `weekly_plans`, `daily_plans` (`tasks` JSONB, one task-dict per day today),
`plan_status` (append-only history). 5 endpoints under `/api/v1/plans`. **No ownership check.**
`IDailyPlanRepository` gained a read method, `list_by_study_plan_id`, added later for the Calendar
integration (originally write-only).

### Recall Agent (`docs/recall-database.md`, `-forgetting-trend.md`, `-algorithm.md`,
`-service.md`, `-pipeline.md`, `-api.md`)
Custom spaced repetition — **explicitly neither SM-2 nor FSRS**. `ForgettingTrendService` (recency-
weighted score, ±0.05 slope trend). `RecallIntervalCalculator` (multiplicative named factors:
accuracy/confidence/difficulty/miss-penalty, clamped 1–90 days). `RecallService.recommend()` is
read-only; `RecallPipeline.run()` adds the write (upserts `recall_schedule`). Tables:
`study_sessions` (shared with Progress), `revision_history`, `recall_schedule`. 4 endpoints under
`/api/v1/recall`; `POST /revisions` records + immediately reschedules. No revision history →
`InsufficientRecallHistoryError` → 404. `missed_count` is never incremented (no time-based sweep
exists).

### Progress Service (`docs/progress-database.md`, `-tracking-service.md`, `-analytics.md`,
`-pipeline.md`, `-api.md`)
Tables: `study_progress` (1/user), `topic_progress` (1/user+topic), `daily_statistics` (no writer
yet), plus `study_sessions.study_hours` (extends the Recall table rather than forking it).
`StudyTrackingService.record_study()` — append session + roll up both tables in one transaction
(completion is a ratchet, never un-completes). `ProgressAnalyticsService.get_analytics()` —
read-only snapshot: overall/subject completion, average_score (mean over *scored* topics, `None`
if none scored yet — score-tracking itself is unbuilt), strong/weak topics (≥0.8/<0.5).
`ProgressPipeline.run()` = record_study → analytics (analytics computed *after* the save so it
reflects the just-recorded event). 4 endpoints under `/api/v1/progress`
(`GET`, `POST /study`, `PATCH /score`, `GET /analytics`); untracked user gets `200` + empty
snapshot, not `404`. `PATCH /score` is the only writer of `topic_progress.average_score` today.

### Google Calendar integration (4 stages, all this session)
1. **OAuth2** (`docs/google-calendar-auth.md`) — `GoogleOAuthClient` (protocol only, `httpx`),
   signed short-lived `state` JWT carries `user_id` through Google's unauthenticated redirect,
   `GoogleCalendarAuthService` (`get_authorization_url`/`complete_authorization`/
   `get_valid_access_token` — the one place refresh happens, 60s safety buffer). Tokens encrypted
   at rest with **Fernet** (`core/security/token_encryption.py`, new `TOKEN_ENCRYPTION_KEY` env
   var) — reversible, unlike password hashing, because the raw token must be recoverable to call
   Google's API. Table: `google_calendar_tokens` (1/user). **Deliberately separate from app
   login** — Google Sign-In as an app auth method was considered and declined (user decision) to
   avoid coupling identity to authorization; `AuthService` is untouched.
2. **Events** (`docs/google-calendar-events.md`) — `GoogleCalendarClient` (Calendar API v3 HTTP),
   `GoogleCalendarService` (create/update/delete/get_events, `calendar_id="primary"` default,
   **timed events only** — no all-day support). Every call reuses
   `get_valid_access_token()`. No Planner/Recall awareness in this layer.
   `CalendarAgentNode` (`agents/calendar/node.py` + `agents/calendar/models/state.py`) is a
   graph-ready node wrapping this service 1:1 (`action` discriminator over
   create/update/delete/get, no business logic, no graph) — same posture as the other agents'
   `*Node` classes, verified against a fake service.
3. **Planner integration** (`docs/planner-calendar-integration.md`) —
   `PlannerCalendarSyncService` in `agents/orchestrator/` (new package, first tenant):
   `approve_and_sync(plan_id)` calls `ApprovalService.approve()` (unchanged) then `sync_events()`
   creates-or-updates one event per daily task (fixed 09:00 UTC start — no `tzdata` installed
   here, so per-user IANA zones were rejected as a silent-mismatch risk), keyed by a new
   `planner_calendar_events` table (1/`daily_plan_id`+task index — `study_plan_id` FK cascades,
   `daily_plan_id` deliberately plain data so it survives a plan regenerate). `delete_events
   (plan_id)` removes every event a plan has ever synced; not auto-wired to
   `ApprovalService.regenerate()` yet. Per-task Google failures are **counted**, not fatal
   (`failed_task_count`); a not-connected user raises after the approval has already committed
   (can't be rolled back). **No Recall coupling.**
4. **Recall integration** (`docs/recall-calendar-integration.md`) —
   `RecallCalendarSyncService.generate_and_sync(user_id, topic_id)`, also in `agents/orchestrator/`.
   Calls `RecallPipeline.run()` **as an opaque black box** (never imports the trend/interval
   algorithm classes directly — "do not calculate recall" is structural). Table
   `recall_calendar_events` (1/user+topic) tracks which Google event id belongs to which topic so
   repeat calls **update** the same event instead of duplicating; self-heals (recreates) if the
   linked event was deleted on Google's side (404 on update). `delete_event(user_id, topic_id)`
   removes a topic's revision event and its mapping row (`False`/no-op if never synced); no route
   wires it in yet.
5. **Schemas** (`docs/calendar-event-schemas.md`) — `CalendarEvent` (mirrors the domain entity),
   `StudyTaskEvent`, `RevisionEvent` (both nest `CalendarEvent` + source context).
6. **Calendar API** (`docs/calendar-api.md`) — `/api/v1/calendar`: `POST /connect` (reuses
   `get_authorization_url`, no new OAuth infra — Google still redirects to the existing
   `/integrations/google-calendar/callback`), `DELETE /disconnect` (new
   `delete_by_user_id` repo method; 404 if never connected), `POST /sync/plan/{plan_id}` (reuses
   `approve_and_sync` — this is the deferred "wire approval to calendar" step; the plain
   `/plans/{id}/approve` route is untouched), `POST /sync/recall` (reuses `generate_and_sync`,
   returns a real `RevisionEvent` — the one place that schema got wired in; `StudyTaskEvent` is
   still unused because pairing batch events back to source tasks isn't safely reconstructable
   once any task has failed).

### MCP — Notion (`backend/mcp/notion/`)
**Empty — nothing built.** Would need its own OAuth (Notion is a separate provider; Google login
doesn't help it).

### Current Affairs Service
**Not built at all** — no docs, no code. Listed in the original architecture spec only.

### Frontend (`frontend/src/`)
React 19 + Vite 8 + TypeScript + Tailwind 4, React Router 7 (`createBrowserRouter`), TanStack
Query 5, axios. Fully built as a client for nearly the whole backend surface — structured to
mirror the backend's domain boundaries:
- `app/router.tsx` — `GuestOnlyRoute` (`/login`, `/register`) vs. `ProtectedRoute` (redirect-based,
  `useIsAuthenticated`) wrapping `AppLayout` for the 8 authed pages: Dashboard, Study, Tests,
  Planner, Progress, Recall, Calendar, Settings — one page per backend agent/service.
- `lib/axios.ts` — single `apiClient`; response interceptor auto-refreshes the access token on a
  401 (de-duped in-flight refresh promise so concurrent 401s share one `/auth/refresh` call),
  clears tokens and calls a registered `onUnauthorized` handler on refresh failure. A separate
  `refreshClient` (no interceptors) makes the refresh call itself so a failed refresh can't
  re-enter the retry flow. `NO_REFRESH_PATHS` excludes the auth endpoints themselves from the
  retry logic.
- `stores/authStore.ts` — hand-rolled observable (`subscribe`/`getSnapshot`, no Zustand/Redux)
  feeding `useSyncExternalStore` via `useAuth`; `stores/themeStore.ts` is the theme equivalent.
- `services/*Service.ts` — one thin wrapper per backend router (auth, calendar, documents,
  googleCalendar, orchestrator, plans, progress, recall, study, tests), re-exported from
  `services/index.ts`; `hooks/use*.ts` wrap these in TanStack Query; `types/*.ts` mirror the
  backend's Pydantic schemas per domain.
- `features/{calendar,dashboard,planner,progress,recall,settings,study,tests}/` — small
  presentational components per domain, composed into pages (e.g. `DashboardPage` = 5 widgets:
  today's tasks/recall, upcoming tests, progress summary, recent activity).

**Known gaps**: `documentsService.ts` and `orchestratorService.ts` exist but are **unused by any
page or hook** — there is no knowledge-base/document-upload UI (`POST /documents/upload` and
friends are backend-only) and no UI wired to the LangGraph orchestrator route; every page calls
its own agent/service endpoints directly, not `/orchestrator/query`. No Notion or Current Affairs
UI either, since those don't exist on the backend.

## Database tables (25 total)

| Domain | Tables |
|---|---|
| Auth | `users`, `refresh_tokens` |
| Knowledge Base | `documents`, `chunks`, `embeddings_metadata` |
| Planner | `study_plans`, `monthly_plans`, `weekly_plans`, `daily_plans`, `plan_status` |
| Test Agent | `tests`, `questions`, `test_attempts`, `answers`, `scores` |
| Recall | `study_sessions`*, `revision_history`, `recall_schedule` |
| Progress | `study_progress`, `topic_progress`, `daily_statistics` (*shares `study_sessions` above) |
| Google Calendar | `google_calendar_tokens` |
| Orchestrator (Recall↔Calendar) | `recall_calendar_events` |
| Orchestrator (Planner↔Calendar) | `planner_calendar_events` |

## API surface (routers registered in `backend/main.py`, all under `/api/v1`)

| Router | Prefix | Notes |
|---|---|---|
| `auth` | `/auth` | register/login/refresh/logout/me — no auth required |
| `calendar` | `/calendar` | connect/disconnect/sync-plan/sync-recall |
| `documents` | `/documents` | upload/list/get/progress/delete (delete = admin only) |
| `google_calendar` | `/integrations/google-calendar` | authorize/callback (no auth)/status |
| `orchestrator` | `/orchestrator` | `POST /query` — **newest router**, the one route that invokes the LangGraph suite (`docs/orchestrator-api.md`); every other router still calls pipelines/services directly |
| `plans` | `/plans` | create/get/approve/reject/regenerate |
| `progress` | `/progress` | get/study/score/analytics |
| `recall` | `/recall` | generate/schedule/confidence/revisions |
| `study` | `/study` | `POST /query` — **no auth**, deliberate |
| `tests` | `/tests` | create/submit/result/analytics |

## Key dependencies (`backend/requirements.txt`)

fastapi, uvicorn, sqlalchemy[asyncio]+asyncpg, alembic, pyjwt, pwdlib[argon2], pydantic(+email)/
pydantic-settings, python-multipart, pypdf + pymupdf (PDF), langdetect, openai, chromadb (+pinned
`posthog<4` for a telemetry signature mismatch), rank-bm25, **httpx** (pinned explicitly this
session — Calendar/OAuth HTTP calls), **cryptography** (Fernet token encryption, added this
session), **pytest** + **pytest-asyncio** (added in a later session — the first real unit test
suite in this repo, `backend/tests/unit/`, ~200 tests covering the retrieval/citation/answer-
generation work below).

## Cross-cutting known gaps (still open as of the latest docs)

- **One route now uses the graph layer** — `POST /api/v1/orchestrator/query`
  (`docs/orchestrator-api.md`) builds `backend/graphs/orchestrator_graph.py` from real
  dependencies and calls `ainvoke()`. Every *other* existing FastAPI route still calls the
  underlying pipelines/services directly, not a graph. No exception-to-status-code mapping on
  this new route (a genuine, accepted gap — see the doc). The older per-agent `agents/*/node.py`
  wrappers (Recall/Planner/Test/Progress/Calendar) remain a separate, still-unused layer — the
  graphs call pipelines/services directly, not those node classes.
- **No ownership/authorization checks** on Test Agent result/analytics, Planner read/lifecycle, or
  Sync Plan endpoints — any authenticated user can act on any other user's resource by id.
- **No Notion MCP, no Current Affairs service.** Frontend is now built (see Frontend section
  above) but has no knowledge-base/document-upload UI and nothing wired to the orchestrator route.
- **No contextual embedding at ingestion** (upload accepts no book metadata).
- **`missed_count` never increments** (needs a time-based "missed revision" sweep, not built).
- **Score-tracking is partially built** — `topic_progress.average_score` has a manual writer
  (`PATCH /progress/score`) and now two automatic ones: `TestProgressSyncService`
  (`docs/test-progress-integration.md`, Test Graph's `progress_update` node) sets it from a test
  attempt's percentage (scale-converted to `[0, 1]`); `RecallProgressSyncService`
  (`docs/recall-progress-integration.md`, Recall Graph's `progress_update` node) sets it from the
  recall schedule's rolling accuracy (already `[0, 1]`). None of the three writers blend with
  prior scores or each other's (overwrite, not a rolling average) — whichever ran most recently
  wins for a given topic.
- **Google Calendar Disconnect is local-only** (no call to Google's revoke endpoint).
- **`StudyTaskEvent` schema is unused** — Sync Plan's response is a flat event list, not paired
  per-task, since that pairing breaks once any task fails without changing the sync service's
  return shape.
- **No re-ingestion/retry** for a failed document; **no per-user timezone** anywhere calendar
  events are built (fixed UTC, `tzdata` not installed in dev).
- Cross-agent bridges are all **by convention only** (opaque `topic_id` string, no `topics`
  table): a graded test doesn't create a revision row, a study session isn't linked to the Study
  Agent, etc.

## Where to look next

Full per-stage detail, exact method signatures, and each stage's own "Verified behavior" section
live in `docs/<stage-name>.md` — file names match the module headings above almost exactly (e.g.
`docs/recall-calendar-integration.md`, `docs/calendar-api.md`). `skills/architecture.md` is the
original one-shot architecture-design prompt (folder structure / responsibilities / data flow,
no code) that kicked the whole project off; `skills/softwarearchitect.md` is the standing
coding-rules prompt every stage was built under.

`docs/backend-live-verification.md` is a point-in-time snapshot (2026-07-05) of a full pass
exercising every backend feature through a live server — not a per-stage doc, but a whole-API
verification run, including the real Google Calendar OAuth flow and a standalone-script finding
that both configured LLM providers (OpenAI, Anthropic) currently have no usable credits (Voyage/
Groq do). Treat it as a snapshot, not a standing doc — re-verify before trusting its specifics if
much time has passed or the `.env` providers change.
