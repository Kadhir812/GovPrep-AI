# Study Agent

Answers a student's question from the ingested knowledge base, tailored to what the question is
asking for (explain / compare / example / summarize), grounded strictly in retrieved textbook
content with citations, related topics, and a confidence score. Built as standalone stages wired
by one sequential pipeline and exposed through one API endpoint — intent detection now also
drives deterministic metadata-filter scoping (`IFilterBuilder`) alongside answer-style selection. `langgraph` is now a real
dependency (see [study-agent-state.md](study-agent-state.md) for the graph-ready `StudyAgentState`
that predates it, unused by the graph below) and a real graph exists: `build_study_graph()`
(`graphs/study_graph.py`) compiles `START -> study_service -> END` over the shared `GraphState`
(`graphs/state.py`), calling `StudyAgentPipeline.run()` exactly as this route does — no RAG
logic duplicated, no business logic added. It isn't wired to a route; only
`graphs/orchestrator_graph.py` calls it, routing to it when `state["agent"] == "study"`.

## Flow

```
question: str
  -> Query Processing      (IQueryProcessor)        -> ProcessedQuery          } run independently
  -> Intent Detection      (IIntentClassifier)      -> IntentPrediction         } off the raw question
  -> Agentic RAG           (AgenticRagRetrieval)    -> RagRetrievalResult       } builds a MetadataFilter
                                                                                  via IFilterBuilder, then
                                                                                  delegates to RagRetrievalService
                                                                                  (query expansion + hybrid
                                                                                  retrieval + rerank + citations)
  -> Prompt Builder        (IStudyPromptBuilder)    -> BuiltPrompt (intent-specific)
  -> Answer Generation     (StudyAnswerGenerator)   -> GeneratedAnswer
  -> Response Formatting   (StudyResponseFormatter) -> StudyAgentResponse{answer, citations,
                                                        related_topics, retrieved_chunks,
                                                        confidence_score}
```

`StudyAgentPipeline` (`backend/agents/study/study_agent_pipeline.py`) sequences the stages —
purely sequential method calls, every collaborator constructor-injected, same shape as
[rag-pipeline.md](rag-pipeline.md). Query processing is not drawn as a decision stage: it runs
alongside intent detection to produce the `ProcessedQuery` that retrieval needs.

## Layers

| Stage | Path | Key types |
|---|---|---|
| State schema | `backend/agents/study/models/{state,conversation_turn}.py` | `StudyAgentState`, `ConversationTurn` — see [study-agent-state.md](study-agent-state.md) |
| Intent detection | `backend/agents/study/intent/` + `domain/entities/intent.py`, `domain/interfaces/intent_classifier.py` | `Intent`, `IntentPrediction`, `IIntentClassifier`, `IntentClassifier`, `DEFAULT_INTENT_RULES`, `DEFAULT_INTENT_KEYWORDS` |
| Filter builder | `backend/agents/study/retrieval/{filter_builder,null_filter_builder}.py` + `domain/interfaces/filter_builder.py` | `IFilterBuilder`, `FilterBuilder`, `NullFilterBuilder` — see [metadata-filtering.md](metadata-filtering.md) |
| Agentic RAG | `backend/agents/study/retrieval/agentic_rag.py` + `domain/entities/rag_retrieval_result.py`, `domain/interfaces/rag_retrieval_pipeline.py` | `AgenticRagRetrieval`, `RagRetrievalResult`, `IRagRetrievalPipeline` |
| Retrieval impl | `backend/services/knowledge_base/rag_retrieval_service.py` | `RagRetrievalService` — shared with [rag-pipeline.md](rag-pipeline.md) and [test-agent.md](test-agent.md); also runs [query expansion](query-expansion.md) |
| Prompt builder | `backend/agents/study/prompting/` + `domain/interfaces/study_prompt_builder.py` | `IStudyPromptBuilder`, `StudyPromptBuilder`, `GROUNDING_INSTRUCTIONS`, `INTENT_INSTRUCTIONS`, `INSUFFICIENT_EVIDENCE_NOTICE` |
| Answer generation | `backend/agents/study/generation/study_answer_generator.py` | `StudyAnswerGenerator` — delegates to `IAnswerGenerator` |
| Response formatting | `backend/agents/study/formatting/study_response_formatter.py` + `agents/study/models/response.py` | `StudyResponseFormatter`, `StudyAgentResponse` |
| Pipeline | `backend/agents/study/study_agent_pipeline.py` | `StudyAgentPipeline` |
| API | `backend/api/v1/{routes,schemas,dependencies}/study.py` | `POST /api/v1/study/query` |

## Intent detection

Rule-based only — no LLM, no retrieval. Originally a first-match-wins regex classifier; now a
**weighted rule engine**: `classify_with_confidence(query) -> IntentPrediction{intent, confidence}`
scores every intent by summing the weight of every matching keyword/phrase rule (`DEFAULT_INTENT_RULES`,
constructor-injectable, same pluggable-default pattern as `DEFAULT_ABBREVIATIONS`
([query-processing.md](query-processing.md))) — so a query can accumulate evidence for more than
one intent instead of stopping at the first hit. The highest-scoring intent wins; `confidence` is
that intent's share of the total matched weight, `0.0` when nothing matched at all. Ties are broken
by the rule dict's own order — every intent before `Explain`, which stays last as the generic
fallback — preserving the original first-match-wins behavior for that case: "Compare X and give an
example of Y" still resolves to `COMPARE`. No match falls back to `EXPLAIN` with `confidence=0.0`
(an unrecognized study question is still most often asking for an explanation).
`classify(query) -> Intent` still exists, now a one-line wrapper around
`classify_with_confidence(query).intent`, so existing callers are unaffected.

**Phase 2 Module 1 (2026-07-11)** extended `Intent` from 4 to 8 members, adding the 7 required
study modes (Explain/Simplify/Compare/Examples/Key Points/Short Notes/Revision Notes; `Summarize`
remains as an 8th, non-required, still-functional intent) — full design, keyword table, and the
one real keyword-collision bug found and fixed during testing in
[study-modes.md](study-modes.md). `enumerate`/`outline`/`key points` moved from `Summarize` to the
new `Key Points` intent; `in brief` moved to `Short Notes` — `Summarize` keeps
summarize/summarise/summary/overview/recap/"in short"/list(0.5, unchanged for the reason below).
`list` was deliberately added at **half weight** (`IntentRule("list", weight=0.5)`) rather than
full weight — this textbook series uses "list" as core Political Science subject matter (Union
List/State List/Concurrent List, see [query-processing.md](query-processing.md)'s stopword
exception for the same word), so an unweighted match would wrongly out-vote a stronger single
signal like `what is`.

## Filter builder

`IFilterBuilder.build(processed_query, intent_prediction, document_ids=None, subjects=None) ->
MetadataFilter | None` — deterministic, rule-based, no LLM (see
[metadata-filtering.md](metadata-filtering.md) for the full design). `FilterBuilder` is the only
place in the codebase allowed to construct a `MetadataFilter`; `AgenticRagRetrieval` depends on the
interface, never builds one itself. Checks glossary/exercise keyword triggers against the query
text first (independent of intent), then falls back to the same `content_type IN (concept, table)`
mapping for **every** remaining intent — this branch was never keyed on which intent won, only on
whether glossary/exercise fired and whether confidence is nonzero, which is exactly why adding the
4 new study-mode intents (Phase 2 Module 1) required zero changes here; verified explicitly by
`test_filter_builder.py` parametrizing over the full `Intent` enum. Returns `None` when
`intent_prediction.confidence <= 0.0` (no lexical evidence at all — narrowing to "concept" would
risk hiding a valid glossary/exercise answer for a query the classifier couldn't read at all).
Toggled off entirely via `retrieval_metadata_filtering_enabled=False`
(`RETRIEVAL_METADATA_FILTERING_ENABLED` env var), which swaps in `NullFilterBuilder` (always
returns `None`) instead — the Study Agent is the only caller with a filter builder to toggle; the
Test Agent's retrieval never had one.

## Agentic RAG retrieval

`AgenticRagRetrieval.run(processed_query, intent_prediction) -> RagRetrievalResult{retrieved_chunks,
citations}` — retrieval **without answer generation, by construction**: it depends on
`IRagRetrievalPipeline` (retrieve-only interface), so there is no answer-generation collaborator to
call even accidentally, and `RagRetrievalResult` has no `answer` field to populate. Builds a
`MetadataFilter` via the injected `IFilterBuilder` (see above) and passes it to
`IRagRetrievalPipeline.retrieve(processed_query, metadata_filter=...)`.

The implementation behind that interface is `RagRetrievalService` — expand query → embed →
hybrid retrieval → rerank → citations (including the per-unique-document title resolution
described in
[rag-pipeline.md](rag-pipeline.md#resolving-citation-document-names-without-breaking-layering)).
Query expansion ([query-expansion.md](query-expansion.md)) broadens the embedding text and BM25
keywords only — reranking and everything downstream still sees the original, unexpanded question.
It was extracted out of `RagPipeline.run()` when wiring the Study Agent API exposed that reaching
retrieval through the full pipeline meant constructing unused prompt/answer collaborators.
`RagPipeline` now composes `RagRetrievalService` internally — public constructor and `run()`
behavior unchanged, re-verified with fakes after the refactor — so retrieval logic has exactly
one home.

## Prompt builder

`StudyPromptBuilder.build(user_query, intent, chunks) -> BuiltPrompt` — text assembly only, no
LLM call, same scope as [prompt-builder.md](prompt-builder.md), and reuses its `BuiltPrompt` /
`Citation` entities and `build_citation_label` rather than duplicating them. What's new is
intent-awareness and the Study Agent's grounding contract:

- `GROUNDING_INSTRUCTIONS` is prepended to **every** intent's system prompt, unconditionally:
  always answer only from retrieved context, never invent facts, cite every claim with its
  marker.
- Tuned for TNPSC-style exam preparation: prefer the textbook's own wording for key facts/terms/
  definitions over paraphrasing; preserve definitions rather than compressing them into a vague
  one-liner; being concise is fine but never at the cost of dropping a specific fact/name/number/
  definition the context provides (don't over-summarize); rely on a single chunk when it already
  answers the question, only combining multiple chunks when the question genuinely requires it.
- If context is insufficient, the model is instructed to respond with **exactly**
  `INSUFFICIENT_EVIDENCE_NOTICE` — the literal string `"I couldn't find enough evidence."` —
  and nothing else.
- `INTENT_INSTRUCTIONS[intent]` is layered on top: distinct phrasing per intent, one dict entry
  each — this is the entire routing mechanism, and the entire reason adding a new study mode
  never touches `StudyPromptBuilder` itself. `EXPLAIN` no longer says "in your own words" (it
  directly conflicted with the textbook-wording rule above) — now "staying close to the
  textbook's own wording for key terms and definitions." `SUMMARIZE` says "without omitting a
  definition the context explicitly gives," so brevity can't come at the cost of dropping one.
  `COMPARE`/`EXAMPLE` unchanged. The 4 study-mode intents added in Phase 2 Module 1 (Simplify/Key
  Points/Short Notes/Revision Notes) each get their own instruction shaping the response's
  format/register while inheriting `GROUNDING_INSTRUCTIONS` unchanged — full instructions and the
  live-verified proof they produce recognizably different, still-grounded, still-cited output per
  mode in [study-modes.md](study-modes.md). Injectable per book/subject/tone via the constructor.

Empty `chunks` renders a `NO_CONTEXT_PLACEHOLDER` context block and `citations == ()` — which is
also what triggers the answer generator's deterministic short-circuit below.

## Answer generation

`StudyAnswerGenerator.generate(prompt) -> GeneratedAnswer` deliberately contains no model-calling
code: it delegates to `IAnswerGenerator` (`OpenAIAnswerGenerator`,
[answer-generator.md](answer-generator.md)) rather than duplicating ~140 lines of
call/retry/structured-output logic. The one behavioral difference the Study Agent needed —
its own insufficient-evidence wording — became a constructor parameter on the shared generator:
`OpenAIAnswerGenerator(no_context_answer=INSUFFICIENT_EVIDENCE_NOTICE)`. The empty-citations
pre-flight short-circuit then returns the Study Agent's exact required string without spending an
API call; the default wording (and every existing `RagPipeline` caller) is unchanged.

Grounding is enforced the same two-mechanism way as the base generator: prompt-level instructions
plus the model's structured `sufficient_evidence` / `citations_used` self-report. Verified with a
mocked OpenAI client: no-context path returns the exact string with zero API calls; a
populated-context path parses a grounded, cited answer.

## Response formatting

`StudyResponseFormatter.format(generated_answer, retrieval_result) -> StudyAgentResponse` — pure
assembly from what earlier stages already produced; no retrieval, no LLM. Three fields are derived
deterministically:

- **`citations`** — filtered to the chunks the model's own `citations_used` self-report actually
  referenced, not one-per-retrieved-chunk. `CitationGenerator` itself (the generic RAG module,
  still used as-is by `RagPipeline`/the retrieval evaluator) keeps its original "always attach a
  citation, independent of what the LLM says it used" contract — that's still the right behavior
  for a component that must produce a citation trail even when a model's self-report can't be
  trusted. Only this Study Agent-specific formatting step narrows the *displayed* set down to what
  the prose actually cites, since showing every retrieved-but-unused candidate (e.g. a same-keyword
  match from an unrelated unit that never gets mentioned) was misleading students into treating
  retrieval noise as a used source. Falls back to the full retrieved list if `citations_used` is
  empty, so a real, evidenced answer never renders as sourceless.
- **`related_topics`** — distinct `section` → `heading` → `unit` labels across the retrieved
  chunks (same fallback chain as [citation-generator.md](citation-generator.md)), deduped,
  first-seen order: the topics retrieval actually surfaced, not an LLM suggestion.
- **`confidence_score`** — `0.0` whenever the model judged evidence insufficient or nothing was
  retrieved (that judgment overrides everything); otherwise the highest fused retrieval score
  among the chunks the answer actually cited (falling back to all retrieved), squashed into
  (0, 1) via `score / (score + 1)` — the same display-only normalization idiom as
  `ChromaVectorIndex._distance_to_score`. A coarse, best-effort number, not a calibrated
  probability — same honesty policy as `progress_percent` in
  [knowledge-base-api.md](knowledge-base-api.md#processing-progress).

No new interface: this is glue, like `AgenticRagRetrieval` — only swappable-algorithm stages
(intent, prompt) got interfaces.

## API

`POST /api/v1/study/query` — **no authentication** (deliberate, per spec; every other route in
this app requires a Bearer token — verified `security_requirements == []` on this route only).

Request `{"question": "...", "document_ids": ["<uuid>", ...], "subjects": ["history", ...]}` →
Response:
```json
{"answer": "...", "citations": [{"chunk_id", "document_name", "unit", "section", "page"}],
 "related_topics": ["..."], "confidence": 0.0}
```
`unit`/`section` render as clean identifiers ("Unit 2", "Section 2.2") rather than raw stored
metadata — see [citation-generator.md](citation-generator.md).

`document_ids` and `subjects` (both optional) scope retrieval to the listed ingested books /
subjects — the Study page's two dropdowns. Omitted/empty means unscoped. Threaded
route → `StudyAgentPipeline.run()` → `AgenticRagRetrieval` → `IFilterBuilder.build()`, which
merges them into the `MetadataFilter` as `is_in` entries (see
[metadata-filtering.md](metadata-filtering.md)). The orchestrator path carries the same
selections via `GraphState["metadata"]` (`graphs/study_graph.py`) — that's the route the
frontend actually uses.

`GET /api/v1/study/subjects` (same no-auth posture) returns the distinct subjects present in the
corpus — the subject dropdown's options, served from a process-level cache rescanned only when
the collection's chunk count changes (`services/knowledge_base/subject_catalog.py`).

`get_study_agent_pipeline` (`api/v1/dependencies/study.py`) composes the real stack per request:
OpenAI embeddings/answers, Chroma + BM25 hybrid retrieval via `RagRetrievalService`, and the five
Study Agent stages. `EmbeddingError`/`AnswerGenerationError` map to `502`; anything else surfaces
as `500`.

## Verified behavior

Full `StudyAgentPipeline.run()` chain verified end-to-end with fake retrieval/LLM collaborators
(no OpenAI/Chroma/Postgres): correct grounded answer with citation, `related_topics` from chunk
metadata, confidence in (0, 1); plus the route registering at the expected path with no auth
requirement, and `RagPipeline.run()` unchanged after the retrieval extraction.

## Known gaps / next steps

- ~~`BM25Index(corpus=vector_index.get_all())` is rebuilt from a full Chroma scan per request~~ —
  **resolved**: `get_cached_bm25_index()` (see [bm25-caching.md](bm25-caching.md)) reuses a
  process-level cached index while the collection's chunk count is unchanged, rebuilding only when
  it changes.
- No conversation history: `StudyAgentState.conversation_history` exists as schema, but the
  pipeline takes one question — nothing writes or replays turns yet.
- `StudyAgentState` itself still isn't threaded through the pipeline — stages pass plain values.
  The graph that now exists (`graphs/study_graph.py`) uses the shared `GraphState`
  (`graphs/state.py`) instead, not this per-stage state — `StudyAgentState` remains unused
  schema, a future internal-node breakdown's concern, not this task's.
- The insufficient-evidence contract is prompt-level for the retrieved-but-irrelevant case (the
  model judges `sufficient_evidence`); only the nothing-retrieved case is deterministic.
- Confidence is uncalibrated; intent detection is lexical/English-only.
- The prompt-instruction changes (textbook wording, anti-over-summarization, definition
  preservation) are verified as instructions actually sent to the model, not as model output —
  there's no live, non-deterministic API call in this codebase's test suite; empirical
  confirmation would need a manual or scripted run against real OpenAI/Groq.
