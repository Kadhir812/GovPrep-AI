# Study Agent

Answers a student's question from the ingested knowledge base, tailored to what the question is
asking for (explain / compare / example / summarize), grounded strictly in retrieved textbook
content with citations, related topics, and a confidence score. Built as six standalone stages
wired by one sequential pipeline and exposed through one API endpoint. `langgraph` is now a real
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
  -> Intent Detection      (IIntentClassifier)      -> Intent                  } off the raw question
  -> Agentic RAG           (AgenticRagRetrieval)    -> RagRetrievalResult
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
| Intent detection | `backend/agents/study/intent/` + `domain/entities/intent.py`, `domain/interfaces/intent_classifier.py` | `Intent`, `IIntentClassifier`, `IntentClassifier`, `DEFAULT_INTENT_KEYWORDS` |
| Agentic RAG | `backend/agents/study/retrieval/agentic_rag.py` + `domain/entities/rag_retrieval_result.py`, `domain/interfaces/rag_retrieval_pipeline.py` | `AgenticRagRetrieval`, `RagRetrievalResult`, `IRagRetrievalPipeline` |
| Retrieval impl | `backend/services/knowledge_base/rag_retrieval_service.py` | `RagRetrievalService` — shared with [rag-pipeline.md](rag-pipeline.md) and [test-agent.md](test-agent.md) |
| Prompt builder | `backend/agents/study/prompting/` + `domain/interfaces/study_prompt_builder.py` | `IStudyPromptBuilder`, `StudyPromptBuilder`, `GROUNDING_INSTRUCTIONS`, `INTENT_INSTRUCTIONS`, `INSUFFICIENT_EVIDENCE_NOTICE` |
| Answer generation | `backend/agents/study/generation/study_answer_generator.py` | `StudyAnswerGenerator` — delegates to `IAnswerGenerator` |
| Response formatting | `backend/agents/study/formatting/study_response_formatter.py` + `agents/study/models/response.py` | `StudyResponseFormatter`, `StudyAgentResponse` |
| Pipeline | `backend/agents/study/study_agent_pipeline.py` | `StudyAgentPipeline` |
| API | `backend/api/v1/{routes,schemas,dependencies}/study.py` | `POST /api/v1/study/query` |

## Intent detection

Rule-based only — no LLM, no retrieval. `classify(query) -> Intent` runs whole-word/phrase
case-insensitive regex per intent, checked in priority order **Compare → Example → Summarize →
Explain**: Explain's triggers (`what is`, `describe`, `why`, ...) appear inside almost any study
question, so the more specific intents must win first — "Compare X and give an example of Y"
resolves to `COMPARE`. No match falls back to `EXPLAIN` (an unrecognized study question is still
most often asking for an explanation). Keyword rules are constructor-injectable, the same
pluggable-default pattern as `DEFAULT_ABBREVIATIONS`
([query-processing.md](query-processing.md)). Verified against nine queries covering each
trigger form, the multi-intent tie-break, and the gibberish fallback.

## Agentic RAG retrieval

`AgenticRagRetrieval.run(processed_query) -> RagRetrievalResult{retrieved_chunks, citations}` —
retrieval **without answer generation, by construction**: it depends on `IRagRetrievalPipeline`
(retrieve-only interface), so there is no answer-generation collaborator to call even
accidentally, and `RagRetrievalResult` has no `answer` field to populate.

The implementation behind that interface is `RagRetrievalService` — embed query → hybrid
retrieval → rerank → citations (including the per-unique-document title resolution described in
[rag-pipeline.md](rag-pipeline.md#resolving-citation-document-names-without-breaking-layering)).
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
- If context is insufficient, the model is instructed to respond with **exactly**
  `INSUFFICIENT_EVIDENCE_NOTICE` — the literal string `"I couldn't find enough evidence."` —
  and nothing else.
- `INTENT_INSTRUCTIONS[intent]` is layered on top: distinct phrasing per intent (explain in your
  own words / compare point by point / give concrete examples / summarize without adding new
  information). Injectable per book/subject/tone via the constructor.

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
assembly from what earlier stages already produced; no retrieval, no LLM. Two fields are derived
deterministically:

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

Request `{"question": "..."}` → Response:
```json
{"answer": "...", "citations": [{"chunk_id", "document_name", "section", "page"}],
 "related_topics": ["..."], "confidence": 0.0}
```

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

- `BM25Index(corpus=vector_index.get_all())` is rebuilt from a full Chroma scan **per request** —
  the same accepted tradeoff documented in [hybrid-retrieval.md](hybrid-retrieval.md), but now on
  a request path; needs a cached/incremental index at real scale.
- No conversation history: `StudyAgentState.conversation_history` exists as schema, but the
  pipeline takes one question — nothing writes or replays turns yet.
- `StudyAgentState` itself still isn't threaded through the pipeline — stages pass plain values.
  The graph that now exists (`graphs/study_graph.py`) uses the shared `GraphState`
  (`graphs/state.py`) instead, not this per-stage state — `StudyAgentState` remains unused
  schema, a future internal-node breakdown's concern, not this task's.
- The insufficient-evidence contract is prompt-level for the retrieved-but-irrelevant case (the
  model judges `sufficient_evidence`); only the nothing-retrieved case is deterministic.
- Confidence is uncalibrated; intent detection is lexical/English-only.
