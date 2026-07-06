# Knowledge Base — RAG Pipeline

Wires the six previously-standalone stages into one query-answering workflow: Query Processing →
Hybrid Retrieval → Reranking → Prompt Builder → Answer Generator → Citation Generator. Purely
sequential method calls — no agent framework, no planning/tool-use loop, no LangGraph.

## Workflow

```
user_query: str
  -> Query Processing        (IQueryProcessor)              -> ProcessedQuery
  -> embed_query               (IEmbeddingService)            -> query_embedding: list[float]
  -> Hybrid Retrieval         (IRetriever)                   -> list[ScoredChunk]
  -> Reranking                 (IReranker)                    -> list[ScoredChunk] (top rerank_top_k)
  -> Prompt Builder           (IPromptBuilder)               -> BuiltPrompt
  -> Answer Generator         (IAnswerGenerator)             -> GeneratedAnswer
  -> Citation Generator       (ICitationGenerator)           -> list[SourceCitation]
  -> RagResult{answer, citations, retrieved_chunks}
```

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Pipeline | `backend/services/knowledge_base/rag_pipeline.py` | `RagPipeline` — orchestrates the workflow above |
| Result entity | `backend/domain/entities/rag_result.py` | `RagResult` — `answer`, `citations`, `retrieved_chunks` |
| New interface | `backend/domain/interfaces/retriever.py` | `IRetriever` — closes the one gap where a workflow stage (hybrid retrieval) had no top-level interface |

`RagPipeline` lives in `services/knowledge_base/`, not `rag/`, because — like
`DocumentIngestionPipeline` (see [ingestion-pipeline.md](ingestion-pipeline.md)) — it needs
`IDocumentRepository` (Postgres) to resolve document titles for citations, and every `rag/` module
is deliberately dependency-free / no-database-access by established convention.

## Usage

```python
from services.knowledge_base.rag_pipeline import RagPipeline

pipeline = RagPipeline(
    query_processor=QueryProcessor(),
    embedding_service=OpenAIEmbeddingService(api_key=settings.openai_api_key),
    retriever=HybridRetriever(vector_index=..., keyword_index=...),
    reranker=BM25Reranker(),
    prompt_builder=PromptBuilder(),
    answer_generator=OpenAIAnswerGenerator(api_key=settings.openai_api_key),
    citation_generator=CitationGenerator(),
    document_repository=SqlAlchemyDocumentRepository(session),
)

result = await pipeline.run("What are Fundamental Rights and are they enforceable?")

result.answer            # str
result.citations         # tuple[SourceCitation, ...] - document_name, section, page, chunk_id
result.retrieved_chunks  # tuple[ScoredChunk, ...] - the reranked chunks that fed the prompt
```

## Modularity

Every named workflow step is a constructor-injected interface — `IQueryProcessor`,
`IEmbeddingService`, `IRetriever`, `IReranker`, `IPromptBuilder`, `IAnswerGenerator`,
`ICitationGenerator`, plus `IDocumentRepository` for citation name resolution. `RagPipeline`
imports none of their concrete implementations. `IRetriever` is new — every other stage already
had a top-level interface (`IReranker`, `IPromptBuilder`, `IAnswerGenerator`,
`ICitationGenerator`), but `HybridRetriever` (see [hybrid-retrieval.md](hybrid-retrieval.md)) did
not; it now implements `IRetriever` so hybrid retrieval is swappable here too, closing that gap.

## `RagResult` shape

`answer` is the plain answer string (`GeneratedAnswer.answer`) — `GeneratedAnswer.sufficient_evidence`
and `.model` are used internally during the pipeline run but not exposed on `RagResult`, matching
the literal three-field return shape this stage was asked for. `citations` comes from
`ICitationGenerator`, not `GeneratedAnswer.citations` — the former is a complete, deterministic
citation for every retrieved chunk (see [citation-generator.md](citation-generator.md)); the
latter is only the subset the model self-reported using. `retrieved_chunks` is the **reranked**
list (post-`IReranker`, not the larger pre-rerank candidate pool from `IRetriever`), since that's
what actually fed the prompt and the answer.

## Resolving citation document names without breaking layering

`ICitationGenerator.generate()` needs a `document_id -> title` mapping (see
[citation-generator.md](citation-generator.md#why-document_names-is-a-plain-dict-not-a-repository-dependency)),
which `RagPipeline._resolve_document_names()` builds by collecting the unique `document_id`s
across the reranked chunks and calling `IDocumentRepository.get_by_id` once per unique id — a
handful of documents per query in practice, not a scan. This keeps `CitationGenerator` itself
free of any database dependency while still letting the pipeline produce real document titles.

## Bug found and fixed while verifying this pipeline

End-to-end testing (real Chroma, real OpenAI embeddings and chat completions, real Postgres)
surfaced a real defect in the already-shipped `BM25Reranker`
(see [retrieval-reranker.md](retrieval-reranker.md)): `rerank()` had no score floor, so with a
small candidate pool it would pad its returned list with zero-relevance chunks just to fill
`top_k` — e.g. asking for the top 3 of a 3-chunk pool returned a completely unrelated chunk
(0.0 BM25 score) alongside two genuinely relevant ones, because there was nothing to displace it.
Fixed by filtering `score > 0` before sorting/slicing, matching the score-floor behavior
`BM25Index.search()` (initial retrieval) already had. Verified this didn't regress
`retrieval-reranker.md`'s existing checks (rerunning them produces the same relevant-chunk
ranking, just without padding), and this pipeline's own end-to-end run: an unanswerable question
against the test corpus was correctly reranked down to zero chunks, which cascaded into
`OpenAIAnswerGenerator`'s no-context short-circuit — the pipeline said "I don't have enough
information" without spending an API call on the final answer, exactly as designed.

## Retrieval half extracted to `RagRetrievalService`

The embed → retrieve → rerank → citations sequence originally lived inline in `run()`; it now
lives in `RagRetrievalService` (`backend/services/knowledge_base/rag_retrieval_service.py`,
implementing the `IRagRetrievalPipeline` interface), which this pipeline composes internally —
constructor signature and `run()` behavior unchanged, re-verified with fakes after the refactor.
The extraction exists so the Study Agent ([study-agent.md](study-agent.md)) and Test Agent
([test-agent.md](test-agent.md)) can depend on retrieval without constructing (or being able to
invoke) the prompt/answer-generation half. `RagPipeline` also exposes `retrieve()` directly for
callers that already hold a `ProcessedQuery`.

## Known gaps / next steps

- `RagPipeline.run()` itself is still not wired into any API route — per
  [knowledge-base-api.md](knowledge-base-api.md)'s explicit "No retrieval endpoints" scope, it
  stays a standalone, injectable pipeline class. (Its retrieval half does now serve requests,
  through the Study and Test Agent endpoints via `RagRetrievalService`.)
- No conversation history / multi-turn support — `run()` takes one question, matching
  [prompt-builder.md](prompt-builder.md)'s own single-turn scope.
- `retrieval_top_k` (default 20) and `rerank_top_k` (default 5, matching
  [retrieval-reranker.md](retrieval-reranker.md)'s own default) are constructor defaults, not
  tuned against real usage data yet.
- `GeneratedAnswer.sufficient_evidence` and `.model` are computed but dropped at the `RagResult`
  boundary (see "RagResult shape" above) — a future caller wanting to surface a "low confidence"
  UI warning would need `RagPipeline` extended to carry that through, or to call
  `IAnswerGenerator` directly instead of going through the full pipeline.
