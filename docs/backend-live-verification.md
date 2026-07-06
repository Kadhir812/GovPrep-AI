# Backend Live Verification (2026-07-05)

A full pass exercising every backend feature through the running app — real HTTP requests against
a live server + Postgres, plus standalone scripts (outside the codebase) for anything blocked by
external provider credits. **No code was changed during this verification** — it's a point-in-time
snapshot of what works, run after the LangGraph/orchestrator work earlier the same day (see
[orchestrator-api.md](orchestrator-api.md)). All test data (users, plans, recall/progress rows,
one uploaded document, real Google Calendar events) was created and then deleted afterward — see
"Cleanup" below.

## Method

Server run locally (`uvicorn main:app`, port 8000 — must match `GOOGLE_REDIRECT_URI` in `.env` for
the OAuth flow to work), driven with `curl` against real endpoints, real Postgres reads/writes, and
(where the user completed it) a real Google account OAuth connection. No mocks, no fakes, no
`response_model` bypassed — this is the same posture as the "Verified behavior" sections in every
other stage doc, just covering the whole API surface in one pass instead of one stage at a time.

## Results by router

| Router | Endpoints exercised | Result |
|---|---|---|
| `auth` | register, login, `/me`, `/refresh` | ✅ all pass |
| `plans` | create, get, approve, reject, regenerate | ✅ all pass |
| `progress` | get (empty snapshot), study, score, analytics | ✅ all pass |
| `recall` | generate (404 before history), revisions (create), generate (succeeds), schedule, confidence | ✅ all pass, including the documented 404-before-history contract |
| `google_calendar` + `calendar` | authorize, status, connect, disconnect, sync/plan, sync/recall | ✅ all pass — see "Google Calendar" below |
| `documents` | upload, list, get, progress, delete (RBAC) | ✅ pass up to the embedding stage (see "Blocked" below); delete correctly 403s for a non-admin |
| `orchestrator` | `intent: recall`, `intent: planner`, `intent: study`, `intent: test` | ✅ `recall` and `planner` **fully succeeded end-to-end**; `study`/`test` blocked on the one external cause below |

## Google Calendar — a real end-to-end pass

This was the deepest check, since it needed a real Google Cloud OAuth client and a real account:

1. **Initial blocker, fixed**: `.env`'s `GOOGLE_CALENDAR_SCOPES` was `.../auth/calendar.readonly` —
   read-only — even though `GoogleCalendarService` does create/update/delete (writes). Fixed to
   `.../auth/calendar`. Also confirmed `GOOGLE_CLIENT_ID`/`GOOGLE_CLIENT_SECRET` were still the
   `replace-me` placeholders; the user supplied real Google Cloud OAuth credentials.
2. **Second blocker, fixed**: the OAuth consent screen was in Google's "Testing" publishing status,
   which rejects any account not explicitly added as a test user — fixed by adding the account in
   Google Cloud Console.
3. Once connected: `POST /calendar/sync/plan/{plan_id}` created **42 real events** for a 6-week
   draft plan (`failed_task_count: 0`), and later, via the orchestrator, **77 real events** for a
   longer plan. `POST /calendar/sync/recall` created 1 real revision event, and a second sync call
   for the same topic **moved the same event** (same Google event id) rather than duplicating it —
   confirming the create-or-update idempotency documented in
   [recall-calendar-integration.md](recall-calendar-integration.md).
4. `DELETE /calendar/disconnect` correctly cleared the connection (204), and a repeat call
   correctly 404'd ("Google Calendar is not connected").
5. A deliberately wrong `user_id` in the `/orchestrator/query` request body was confirmed **inert**
   — the resulting error referenced the real authenticated user's id, not the spoofed one (see
   [orchestrator-api.md](orchestrator-api.md)'s own note on this field).

## Blocked: LLM/embedding provider credits (external, not a code defect)

| Provider | Key valid | Usable credits | Used for |
|---|---|---|---|
| OpenAI | ✅ | ❌ (`insufficient_quota`) | embeddings + chat — Study Agent, Test Agent, document ingestion |
| Anthropic (Claude) | ✅ | ❌ (`credit balance too low`) | not wired into the app; checked as a candidate |
| Voyage AI | ✅ | ✅ | embeddings only |
| Groq | ✅ | ✅ | chat only |

Confirmed for OpenAI by reproducing the identical `insufficient_quota` error calling
`OpenAIEmbeddingService` directly, outside the graph/route entirely — ruling out a wiring bug.
Confirmed for Anthropic by a successful `/v1/models` call (proves the key itself is valid) followed
by a `messages.create()` call returning the credit-balance error specifically. Per explicit
instruction, **no provider was swapped in the app's code** — `OpenAIEmbeddingService` and
`OpenAIAnswerGenerator`/`OpenAIMcqGenerator` remain exactly as built. Voyage and Groq were used only
in standalone scripts outside the codebase, never wired into `rag/` or `agents/`.

### Standalone proof the RAG *shape* is sound (Voyage + Groq)

Since Study/Test can't be driven through the real app without OpenAI credits, the underlying
retrieval-then-generation logic was verified with working providers instead, mirroring each stage's
real contract exactly:

- **Retrieval**: embedded a 6-chunk mixed corpus (civics + biology + economics) and a civics
  question with Voyage's real embeddings API; cosine similarity correctly ranked the on-topic civics
  chunks above the unrelated biology/economics chunks — same shape as
  `RagRetrievalService`/`HybridRetriever`.
- **Generation**: passed the top-ranked chunks to Groq (`llama-3.3-70b-versatile`) under the same
  grounding/citation/no-fabrication system prompt this project's `StudyPromptBuilder` uses; the
  answer correctly cited only the retrieved, relevant chunk.
- **Test Agent**: Groq generated well-formed MCQs (4 options, valid `correct_answer`) for a given
  chapter/subject/difficulty; the real, unmodified `EvaluationService._normalize` /
  `evaluate` logic (`strip().casefold()` comparison, reproduced verbatim, not imported) then graded
  a simulated submission with one exact match, one wrong answer, and one whitespace/case-differing
  match — all three graded correctly.

This confirms the retrieval → generation → grading pipeline design is correct; it does not change
the fact that the real `/study/query` and `/tests` endpoints remain blocked until OpenAI's account
has usable credits (or a future task explicitly asks to swap providers in code).

## Cleanup

- All real Google Calendar events created during testing (77 + 1) were deleted via the app's own
  `PlannerCalendarSyncService.delete_events()` / `RecallCalendarSyncService.delete_event()` methods
  — not manually in the Google UI — and confirmed gone via a live `get_events` call afterward.
- Google Calendar was disconnected via `DELETE /calendar/disconnect`.
- All Postgres rows created during testing (test user, study plans + children, recall schedule/
  revision history, progress rows, one uploaded document + its chunks) were deleted and confirmed
  empty by direct query.
- The one file uploaded to `storage/uploads/` during the Documents test was removed; five other
  pre-existing files in that directory (unrelated to this session) were left untouched.
- The test server and all scratch/temp scripts were stopped and removed.

## Known gaps this pass didn't (and couldn't) touch

- **OpenAI account credits** — outside this session's control; until resolved, `/study/query`,
  `POST /tests`, and document ingestion's embedding stage all fail with `insufficient_quota`.
- **No exception-to-status-code mapping on `/orchestrator/query`** — already documented as an
  accepted gap in [orchestrator-api.md](orchestrator-api.md); every failure above surfaced as a
  plain 500, which is expected, not a new finding.
- **Test/Study through the orchestrator specifically** — never reached a 200 in this pass (blocked
  on the same OpenAI credits); the standalone Voyage+Groq simulation is the closest available proof
  of correctness without them.
