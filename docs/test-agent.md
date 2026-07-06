# Test Agent

Generates multiple-choice tests from the ingested knowledge base, grades student submissions
against the stored questions, and reports per-attempt analytics (weak/strong topics, difficulty
breakdown). Built as three standalone services over five new tables, wired by a two-phase
pipeline, exposed through four API endpoints, and wrapped in one LangGraph-shaped node — no
actual graph yet (`langgraph` is still not a dependency).

Code lives under `backend/agents/testmc/` — renamed from `agents/test/` so pytest's collector
never mistakes a package literally named `test` for a test module.

## Flow

```
Create Test:   chapter/subject/difficulty/question_count
                 -> Query Processing -> RAG retrieval (IRagRetrievalPipeline)
                 -> MCQ generation   (IMcqGenerator, LLM, structured outputs)
                 -> Store            (tests + questions rows, one transaction)

Submit:        test_id + student answers
                 -> Grade against stored questions (deterministic, no LLM)
                 -> Store            (test_attempts + answers + scores, one transaction)
                 -> Analytics        (read-only aggregation over what was just stored)
```

The generation and evaluation sides never share state except through the `questions` table —
the stored rows are the single source of truth for both, so the test a student saw and the key
it's graded against can never disagree.

## Layers

| Stage | Path | Key types |
|---|---|---|
| DB models | `backend/db/models/test_agent/{test,question,test_attempt,answer,score}.py` | `tests`, `questions`, `test_attempts`, `answers`, `scores` |
| Migrations | `db/migrations/versions/2aafa84b7467_*.py`, `ae2bb47e3b6e_*.py` | Create tables; later add `questions.topic`/`.difficulty` |
| Domain entities | `domain/entities/{test,question,generated_mcq,generated_test,student_answer,evaluated_answer,evaluation_result,test_attempt,answer,score,analytics_result,difficulty_breakdown}.py` | Persistence-agnostic dataclasses |
| Repositories | `repositories/postgres/{test,question,test_attempt,answer,score}_repository.py` | One `SqlAlchemy*Repository` per table, behind `I*Repository` interfaces |
| Generation | `backend/agents/testmc/generation/` | `TestGeneratorService`, `OpenAIMcqGenerator` (`IMcqGenerator`), `MCQ_SYSTEM_INSTRUCTIONS` |
| Evaluation | `backend/agents/testmc/evaluation/evaluation_service.py` | `EvaluationService` |
| Analytics | `backend/agents/testmc/analytics/analytics_service.py` | `AnalyticsService` |
| Pipeline | `backend/agents/testmc/test_pipeline.py` + `models/test_pipeline_result.py` | `TestPipeline`, `TestPipelineResult` |
| API | `backend/api/v1/{routes,schemas,dependencies}/tests.py` | Four endpoints under `/api/v1/tests` |
| Node | `backend/agents/testmc/{node.py,models/state.py}` | `TestAgentNode`, `TestAgentState` |

## Database

Five tables, following every existing convention (UUID pk, indexed cascade FKs,
timezone-aware timestamps, no `relationship()`):

- `tests` (title, topic, total_questions) 1→N `questions` (question_text, question_type,
  `options` JSONB, correct_answer, order_index — unique per test — plus `topic`/`difficulty`,
  added by the analytics stage, see below).
- `tests` 1→N `test_attempts` (FK→`users`, status, started_at/completed_at) 1→N `answers`
  (answer_text, is_correct; unique `(test_attempt_id, question_id)`) and 1→1 `scores`
  (total_questions, correct_answers, score_percent; unique FK).

All migrations were real `alembic revision --autogenerate` runs against the live Postgres
container, with `upgrade`/`downgrade`/re-`upgrade` cycles exercised and a final empty
autogenerate confirming zero model/DB drift.

## Test generation

`TestGeneratorService.generate(chapter, subject, difficulty, question_count) -> GeneratedTest`:

- **Retrieval is the existing RAG stack** — processes `"{subject}: {chapter}"` through
  `QueryProcessor`, then calls `IRagRetrievalPipeline` (the same `RagRetrievalService` the Study
  Agent uses, see [study-agent.md](study-agent.md#agentic-rag-retrieval)). No new retrieval code.
- **MCQs only, grounded** — `OpenAIMcqGenerator` uses structured outputs
  (`response_format=json_schema`, same rationale as
  [answer-generator.md](answer-generator.md#structured-output-not-prose-parsing)): exactly 4
  options, `correct_answer` must match one option verbatim, difficulty semantics spelled out in
  the system prompt (easy = single-fact recall, medium = connect two facts, hard =
  apply/distinguish). Malformed questions (wrong option count, key not among options) are
  **dropped with a warning, never stored**; the prompt asks for exactly `question_count` and the
  parser truncates any surplus, so the stored set can come in under but never over.
  `tests.total_questions` records the actual stored count, not the requested one.
- **Topic/difficulty tagging** — each stored question carries `difficulty` (the requested level)
  and `topic` (round-robin from the retrieved chunks' `section` → `heading` → `unit`, since the
  model isn't asked to self-report which excerpt grounded which question — a documented
  best-effort assignment, not exact attribution).
- **No context → no API call** — empty retrieval short-circuits to zero questions
  deterministically, same policy as the answer generator's no-context path.
- Test row + question rows commit in **one transaction** (`IUnitOfWork`); a failure rolls both
  back.

## Evaluation

`EvaluationService.evaluate(test_id, user_id, student_answers) -> EvaluationResult{attempt_id,
score, correct, wrong, percentage}` — deterministic, **no LLM**:

- Grades against the **stored** `questions.correct_answer` via
  `IQuestionRepository.get_by_test_id` — the service has no dependency on `IMcqGenerator`,
  `IRagRetrievalPipeline`, or any LLM/embedding service, so it structurally cannot regenerate or
  re-retrieve.
- Comparison is `strip().casefold()` — whitespace/case-insensitive, nothing fuzzier.
- Duplicate answers to one question: first submission wins (matches the unique
  `(test_attempt_id, question_id)` constraint). An answer for a question outside the test scores
  as incorrect rather than failing the run. **Unanswered questions count as wrong**
  (`wrong = total_questions - correct`), not silently ignored.
- `user_id` is a required input beyond the original task spec — `test_attempts.user_id` is a
  `NOT NULL` FK, so an anonymous attempt isn't representable.
- Stores `test_attempts` (created → `completed` with timestamp), one `answers` row per submitted
  answer, and the `scores` row — all in one transaction. "Evaluate" and "store result" are
  deliberately one operation.

## Analytics

`AnalyticsService.get_analytics(attempt_id) -> AnalyticsResult{score, accuracy, weak_topics,
strong_topics, difficulty_breakdown}` — read-only over what evaluation already stored; no charts,
no history, no cross-attempt trends, single attempt only.

This stage forced the one schema extension: per-question `topic` and `difficulty` didn't exist
(difficulty was only ever prompt input; topic existed once per test, which would collapse
weak-vs-strong to a single bucket). Migration `ae2bb47e3b6e` added both as nullable columns,
populated at generation time as described above.

- Buckets this attempt's answers by question topic: accuracy `< 50%` → weak, `>= 80%` → strong;
  the middle band lands in **neither** list rather than being forced into one — reporting only
  what's knowable, same policy as `progress_percent`
  ([knowledge-base-api.md](knowledge-base-api.md#processing-progress)). Thresholds are named
  constants.
- `difficulty_breakdown`: per-difficulty `{total, correct, accuracy}`. Questions missing
  topic/difficulty fall into `"Unspecified"`/`"unspecified"` buckets rather than being dropped.
- `TestAttemptNotFoundError` / `TestAttemptNotScoredError` distinguish a missing attempt from a
  not-yet-graded one.

## Pipeline

`TestPipeline` (`agents/testmc/test_pipeline.py`) sequences the three services — and is
deliberately **two methods, not one `run()`**:

```python
generated = await pipeline.generate_test(chapter, subject, difficulty, question_count)
# ... caller shows generated.questions to the student, collects answers ...
result = await pipeline.submit(test_id, user_id, student_answers)   # -> TestPipelineResult
```

A single-call design was attempted first and found impossible by writing its own end-to-end
test: student answers reference question ids that don't exist until generation completes and the
test is shown to the student. "Student Submission" is a genuine handoff point in the workflow,
not an input parameter. `submit()` covers Evaluate → Store Results → Generate Analytics
(evaluation and storage being one atomic call, per above) and returns
`TestPipelineResult{evaluation, analytics}`. Supporting this chaining is why `EvaluationResult`
carries `attempt_id`.

## API

Four endpoints under `/api/v1/tests`, all requiring a Bearer token (matching
[knowledge-base-api.md](knowledge-base-api.md)'s convention — unlike the Study Agent endpoint,
no-auth was not specified here):

| Method | Path | Backs onto |
|---|---|---|
| POST | `/tests` | `TestGeneratorService.generate()` — the response **omits `correct_answer`** so the student can't see the key before submitting |
| POST | `/tests/{test_id}/submit` | `EvaluationService.evaluate()` — `user_id` comes from the authenticated user, never the request body |
| GET | `/tests/attempts/{attempt_id}/result` | `ITestAttemptRepository` + `IScoreRepository` directly — too simple a lookup to justify a new service |
| GET | `/tests/attempts/{attempt_id}/analytics` | `AnalyticsService.get_analytics()` — `404` unknown attempt, `409` not yet scored |

`EmbeddingError`/`TestGenerationError` map to `502` on create.

## LangGraph node

`TestAgentNode` (`agents/testmc/node.py`) is the node only — no graph, no `langgraph` import,
same posture as [study-agent-state.md](study-agent-state.md): shaped to drop into a future graph
with zero changes.

- `TestAgentState` is a plain `TypedDict` with an `action: Literal["generate", "submit"]`
  discriminator plus per-action `NotRequired` inputs and outputs.
- `TestAgentNode.__call__(state) -> dict` dispatches to `TestPipeline.generate_test()` or
  `.submit()` and returns a **partial state update** (`{"generated_test": ...}` or
  `{"pipeline_result": ...}`) — the standard LangGraph updated-keys-only node contract. No
  business logic: dispatch-by-discriminator only, same shape as `DocumentParser`'s file-type
  dispatch. An unknown action raises rather than failing silently.

## Verified behavior

Every stage was exercised against the **live Postgres container** (fakes only for OpenAI/Chroma):
generation persisted real test+question rows (malformed-question filtering confirmed with a
deliberately bad structured response); evaluation graded a mixed submission (case/whitespace
variant correct, unanswered counted wrong) and stored attempt/answers/score atomically; analytics
returned the exact expected weak/strong/middle-band split and per-difficulty numbers; the
pipeline's two-phase flow ran end-to-end; all four endpoints were driven through the real app
with `httpx.AsyncClient` (auth enforced — `403` without a token, `404` for unknown attempts,
`correct_answer` confirmed absent from the create response); and the node returned exactly the
right partial-update keys for both actions. All test data cleaned up via cascade deletes.

## Known gaps / next steps

- Get Result / Get Analytics don't check that the attempt belongs to the requesting user — any
  authenticated user can read any attempt by id.
- Topic attribution is round-robin, not true per-question grounding; an LLM self-report field in
  the MCQ schema would make it exact.
- One question type (`mcq`); `question_type` is stored per row so new types are additive.
- No retry/regeneration if the model returns fewer valid questions than requested — the test is
  simply smaller, truthfully recorded.
- `BM25Index` full-corpus rebuild per generation request — same caveat as
  [study-agent.md](study-agent.md#known-gaps--next-steps).
