# `backend/rag/` — RAG library layer

Everything in this folder is **dependency-free library code**: no FastAPI, no SQLAlchemy, no
Postgres. Anything needing the database or the web framework lives in `services/`, `agents/`, or
`repositories/` and *composes* these modules (founding convention — see
`skills/softwarearchitect.md`). Every class implements an interface from `domain/interfaces/`, so
each stage is swappable and unit-testable with fakes.

Two pipelines are assembled from these packages:

```
Ingestion (DocumentIngestionPipeline, services/knowledge_base/):
  parsing → structuring → metadata → chunking → embeddings (contextual) → vector store

Query (RagRetrievalService / RagPipeline, services/knowledge_base/):
  query_processing (+ expansion) → retrieval (hybrid, + metadata filter, + structural boost)
                                 → retrieval (rerank) → citations
                                 → prompting → generation   (RagPipeline only)
```

---

## `parsing/` — file bytes → `ParsedDocument` (pages of cleaned text)

| File | Role |
|---|---|
| `document_parser.py` | Router: picks the right parser by `file_type` (`pdf` / `txt` / `markdown`), raises `UnsupportedFileTypeError` otherwise. |
| `pdf_parser.py` | PyMuPDF extraction with **column-aware reading order**: text blocks grouped into vertical bands (split by full-width blocks ≥ 55% page width), columns detected per band by horizontal-overlap clustering (no midline assumption — works for 1/2/3-column and asymmetric layouts), emitted left→right, top→bottom. Blocks joined with blank lines so each PDF block survives as a paragraph — downstream structuring and chunking rely on that boundary. |
| `txt_parser.py` / `markdown_parser.py` | Single-page parsers: decode, clean, extract heading candidates. |
| `text_cleaning.py` | Artifact stripping (InDesign `.indd` footers, URL lines, page numbers/roman numerals, QR labels, timestamps — with a unit-badge exception), cross-page repeated-line removal (running headers/footers), dehyphenation, whitespace normalization. |
| `heading_utils.py` | Shared heading heuristics: `is_heading_like` (short/unpunctuated/capitalized), markdown heading extraction, `TERMINAL_PUNCTUATION`. |

## `structuring/` — pages → `StructuredDocument` (heading hierarchy + sections)

| File | Role |
|---|---|
| `document_structurer.py` | Combines pages, drops residual artifacts, detects headings by rule, cuts the text into `DocumentSection`s with full heading paths and page ranges. Only unambiguous structural markers become headings; everything else (callouts, diagrams) stays embedded as content. |
| `heading_rules.py` | The rule set + text normalizers: unit/chapter banners (3 extracted shapes normalized to `UNIT n Title`), decimal section/subsection numbers, roman (`I.`/`i.`) and alphabetical (`A.`/`a.`) subsections, whitelisted semantic blocks (Glossary, Evaluation, …). Normalizers repair extraction damage: `merge_wrapped_heading_lines` (heading wrapped over two lines inside its own block), `split_merged_roman_headings` (sequence-aware, immune to "World War II"/"Article IV"), `split_trailing_semantic_labels`. Title tail-trimmer keeps preposition-bearing titles ("Relationship **with other** Social Sciences") while dropping glued prose. |
| `content_type_rules.py` | Heading-keyword → content type classification (`concept` / `exercise` / `glossary` / `front_matter`). |

## `metadata/` — file bytes → `ExtractedMetadata` (title, language, page count)

| File | Role |
|---|---|
| `metadata_extractor.py` | Router by file type (mirrors `document_parser.py`). |
| `pdf_metadata_extractor.py` | pypdf document-info + language detection over parsed text. |
| `txt_metadata_extractor.py` / `markdown_metadata_extractor.py` / `single_page_extractor.py` | Shared single-page implementation, parameterized per format. |
| `language_detector.py` | `langdetect` wrapper returning `None` on failure (honesty over fabrication). |

## `chunking/` — `ParsedDocument` → `list[Chunk]`

| File | Role |
|---|---|
| `recursive_chunker.py` | Orchestrator. **Sections are hard semantic boundaries**: a chunk never mixes text from two headings; sections below `min_tokens` stay standalone (retrieval precision over budget compliance); only oversized sections are split. Budgets: target 400 / overlap 60 / max 512 / min 120 tokens. Each chunk carries its own section's unit / section / heading / full `heading_path` / content type, but `page_start`/`page_end` are resolved from the chunk's own text position (via offsets threaded through `text_splitter.py`/`section_chunker.py`) - a chunk from later in a multi-page section cites the pages it actually spans, not the whole section's range. |
| `section_chunker.py` | Per-section splitting: a section within `max_tokens` is kept whole; larger ones go through the character splitter, then tiny tail pieces coalesce *within the section only*. Note: coalescing a piece that starts with the overlap re-embeds ~60 duplicated tokens inside one chunk — validators must not assume a chunk is a contiguous slice of its section (see `scripts/validate_chunking.py`). |
| `text_splitter.py` | Recursive character splitter over a separator ladder (`\n\n` → headings → `\n` → sentence → word). |
| `token_estimator.py` | ~4 chars/token estimate — bucketing, not exact BPE. |

## `embeddings/` — `list[Chunk]` → vectors

| File | Role |
|---|---|
| `embedding_service_factory.py` | **The one place** every call site builds its embedding service: OpenAI primary → Gemini fallback. Must be identical at ingestion and query time, or corpus and queries end up in different vector spaces. |
| `openai_embedding_service.py` | `text-embedding-3-large` at 1024 dims; batching, thread-pool parallelism, retry with backoff, in-memory SHA-based cache. |
| `gemini_embedding_service.py` | Same contract over Google's REST API via `httpx`. |
| `fallback_embedding_service.py` | Tries primary, falls back only on `EmbeddingError`; both failing raises one combined error. |
| `contextual_embedding.py` | Prepends a contextual header (book/document title, unit → section → heading path, page range) to `chunk.embed_text` before embedding — `chunk.text` is never modified. `ContextualEmbedTextBuilder` (implements `IEmbedTextBuilder`) derives the header from the `Document` entity and is wired into the live ingestion pipeline; the older `BookMetadata` functions remain for hand-supplied metadata. |
| `retry.py` | Generic `retry_with_backoff` shared by embedding + generation services. |

## `query_processing/` — raw question → `ProcessedQuery`

| File | Role |
|---|---|
| `query_processor.py` | normalize → expand abbreviations → extract keywords. |
| `normalizer.py` | Whitespace collapse, lowercase, whole-word abbreviation expansion. |
| `abbreviations.py` | Exam-domain table (`FR` → Fundamental Rights, `DPSP` → Directive Principles); extend here, not in code. |
| `keyword_extractor.py` | Stopword-filtered keywords; deliberately keeps subject-matter words like "state"/"list". |
| `query_expander.py` | `QueryExpander` (`IQueryExpander`) — deterministic term expansion (State → government/population/territory/...), broadens BM25 keywords + dense embedding text only, never the query itself. See [docs/query-expansion.md](../../docs/query-expansion.md). |
| `expansion_rules.py` | Pluggable expansion table, same swappable-data pattern as `abbreviations.py`. |

## `retrieval/` — query → ranked `ScoredChunk`s

| File | Role |
|---|---|
| `vector_index.py` | Read side of the embedded Chroma store (`ChromaVectorIndex`). Creates the collection with explicit `hnsw:search_ef=100` (default 10 makes searches crash with "contiguous 2D array" once deletes accumulate tombstones) and clamps `n_results` to the stored count. `get_all()` feeds the BM25 corpus; `count()` is a cheap metadata-only lookup for cache invalidation. Optional `metadata_filter` translated into Chroma's native `where` (`_to_chroma_where`, the only place that syntax appears). |
| `bm25_index.py` | Okapi BM25 over an in-memory corpus snapshot. Optional `metadata_filter` applied as a Python predicate (`MetadataFilter.matches()`) over the *full* ranked list, so a filtered-out candidate never steals a `top_k` slot from a matching one further down. See [docs/metadata-filtering.md](../../docs/metadata-filtering.md). |
| `bm25_index_cache.py` | `Bm25IndexCache` / `get_cached_bm25_index()` — process-level cache, reused while the collection's chunk count is unchanged (was: rebuilt every request). See [docs/bm25-caching.md](../../docs/bm25-caching.md). |
| `hybrid_retriever.py` | Vector + BM25 fused by **Reciprocal Rank Fusion** (`rrf_k=60`, candidate pool 50 per method) — rank-based fusion because the two score scales are incomparable. Immediately after fusion, an additive **structural relevance boost** (heading/section/unit token overlap, most-specific-field-wins) promotes chunks whose title echoes the query, before the `top_k` cut. |
| `structural_relevance.py` | `structural_relevance_score()` — generic Jaccard-overlap boost signal, no subject-specific keywords. See [docs/hybrid-retrieval.md](../../docs/hybrid-retrieval.md#structural-relevance-boosting). |
| `bm25_reranker.py` | Second, narrower BM25 pass over just the candidate pool (top 5); drops zero-score chunks. Falls back to the incoming order (never `[]`) when *every* candidate has zero keyword overlap with the query, so a real vector-only match is never silently discarded. |
| `tokenizer.py` | Shared lowercase alphanumeric tokenizer for both BM25 passes (and structural relevance scoring). |

*(The write side, `ChromaVectorStore`, lives in `repositories/chroma/` — same persist dir and collection, same HNSW metadata.)*

## `prompting/` — question + chunks → `BuiltPrompt`

| File | Role |
|---|---|
| `prompt_builder.py` | System + user prompt with numbered context excerpts and grounding rules; no LLM call. |
| `prompt_templates.py` | Swappable system instructions (answer only from context, cite `[n]`, admit insufficiency). |
| `citation_formatter.py` | Chunk metadata → human-readable source label ("8.1 Liberalism, Pages 100-102"), best-effort. |

## `generation/` — `BuiltPrompt` → `GeneratedAnswer`

| File | Role |
|---|---|
| `openai_answer_generator.py` | Chat completion with structured outputs (`sufficient_evidence`, `citations_used`); empty-context short-circuits without an API call. |
| `groq_answer_generator.py` | Same contract on Groq. |
| `fallback_answer_generator.py` | Primary → fallback on `AnswerGenerationError` only. |
| `structured_answer_parser.py` | Parses/validates the structured JSON answer, resolves citation markers. |

## `citations/` — chunks → `SourceCitation` list

| File | Role |
|---|---|
| `citation_generator.py` | Deterministic: one citation per retrieved chunk, always — independent of the LLM's self-reported `citations_used`. Renders a `Book -> Unit -> Section -> Pages` hierarchy: extracts a clean identifier ("Unit 2", "Section 2.2") from the normalized `unit`/`section` metadata, humanizing when no identifier can be extracted rather than showing raw underscores. See [docs/citation-generator.md](../../docs/citation-generator.md). |

## `instrumentation/` — Prometheus decorators

Wrappers implementing the same interfaces as what they wrap, adding latency/counter metrics from
`core/rag_metrics.py` / `core/study_metrics.py` without behavior changes:
`instrumented_vector_index.py`, `instrumented_keyword_index.py`, `instrumented_reranker.py`,
`instrumented_answer_generator.py`, `instrumented_study_agent_pipeline.py`.

## `evaluation/` — labeled benchmark → `RetrievalBenchmarkReport`

Measures retrieval quality (Recall@5/@10, MRR, nDCG, latency, content-type and chunk-source
distribution) by calling the real `IRagRetrievalPipeline`, never retrieval internals directly. See
[docs/retrieval-evaluation.md](../../docs/retrieval-evaluation.md).

| File | Role |
|---|---|
| `metrics.py` | Pure IR metric functions — no I/O, no retrieval dependency. |
| `retrieval_evaluator.py` | `RetrievalEvaluator` — depends only on `IQueryProcessor` + `IRagRetrievalPipeline`. |
| `benchmark_loader.py` | Reads a benchmark JSONL file into `list[BenchmarkQuestion]`. |
| `report_writer.py` | Renders/writes JSON (full detail) + Markdown (human-readable) reports. |
| `null_document_repository.py` | No-op `IDocumentRepository` so benchmarking never needs Postgres. |

---

## Key defaults at a glance

| Knob | Value | Where |
|---|---|---|
| Chunk budgets (target/overlap/max/min tokens) | 400 / 60 / 512 / 120 | `chunking/recursive_chunker.py` |
| Embedding model / dims | `text-embedding-3-large` / 1024 | `embeddings/openai_embedding_service.py` |
| Retrieval top-k → rerank top-k | 20 → 5 | `services/knowledge_base/rag_retrieval_service.py`; rerank top-k configurable via `Settings.retrieval_rerank_top_k` |
| Hybrid candidate pool / RRF k | 50 per method / 60 | `retrieval/hybrid_retriever.py`; both configurable via `Settings.retrieval_candidate_pool_size` / `retrieval_rrf_k` |
| Structural relevance boost weight | 0.05 (additive) | `retrieval/hybrid_retriever.py` (`structural_boost_weight`) |
| Query expansion / metadata filtering | both on by default | `Settings.retrieval_query_expansion_enabled` / `retrieval_metadata_filtering_enabled` |
| Chroma HNSW `search_ef` | 100 (explicit) | `retrieval/vector_index.py` + `repositories/chroma/chroma_vector_store.py` |
| Full-width band threshold (PDF columns) | 55% of page width | `parsing/pdf_parser.py` |

## Related tooling

- `scripts/validate_chunking.py` — end-to-end parse→structure→chunk validation (1:1 chunk↔section
  mapping, exact metadata, overlap containment, 100% coverage); exits 1 on failure.
- `scripts/rebuild_chroma_collection.py` — purges HNSW tombstones after delete/re-upload cycles
  (hnswlib never removes deleted vectors in place).
- `scripts/check_chroma_chunks.py` — inspect what's actually stored in Chroma.
- `scripts/retrieval_eval/run_benchmark.py` — Recall@k/MRR/nDCG/latency benchmark against a
  labeled question set; writes a JSON+Markdown report every run.
- `scripts/retrieval_eval/benchmark_bm25_cache.py` — timing comparison, cached vs.
  rebuild-every-request BM25 index construction.
- Per-stage design docs with verified behavior: `docs/document-parsing.md`,
  `-structuring.md`, `-chunking.md`, `docs/embedding-service.md`, `docs/hybrid-retrieval.md`,
  `docs/retrieval-reranker.md`, `docs/prompt-builder.md`, `docs/answer-generator.md`,
  `docs/citation-generator.md`, `docs/rag-pipeline.md`, `docs/metadata-filtering.md`,
  `docs/query-expansion.md`, `docs/bm25-caching.md`, `docs/retrieval-evaluation.md`.

---

## Changelog — retrieval & answer-generation improvements

Everything below was built in one working session, each item independently reviewed/approved
before implementation. Full detail lives in the per-topic docs linked inline; this is the single
place that lists **every** change together. 208 unit tests were added over the course of this work
(`backend/tests/unit/`, `pytest` + `pytest-asyncio`, this repo's first real test suite — none
existed before).

**1. Intent classification → weighted rule engine.**
`agents/study/intent/{intent_classifier,keyword_rules}.py`, `domain/entities/intent.py`
(`IntentPrediction`), `domain/interfaces/intent_classifier.py`. Replaced first-match-wins regex
with weighted scoring (`classify_with_confidence()`; `classify()` kept as a wrapper for backward
compatibility). New vocabulary: `differentiate`, `enumerate`, `outline`, `characteristics`; `list`
added at half weight to avoid out-voting stronger signals (this textbook series treats "list" as
subject matter — Union/State/Concurrent List).

**2. Metadata-aware retrieval.** New: `domain/entities/metadata_filter.py` (`MetadataFilter`),
`domain/interfaces/filter_builder.py`, `agents/study/retrieval/{filter_builder,
null_filter_builder,content_type_keywords}.py`. Modified: `IVectorIndex`/`IKeywordIndex`/
`IRetriever`/`IRagRetrievalPipeline` (+ `metadata_filter` param, default `None`), `ChromaVectorIndex`
(Chroma `where` translation), `BM25Index` (Python predicate), `HybridRetriever`,
`RagRetrievalService`/`RagPipeline`, `AgenticRagRetrieval`. See
[docs/metadata-filtering.md](../../docs/metadata-filtering.md).

**3. Structural relevance boosting.** New: `rag/retrieval/structural_relevance.py`. Modified:
`hybrid_retriever.py` (additive boost applied once, right after RRF fusion, before the `top_k`
cut). A chunk whose heading/section/unit echoes the query now outranks a same-similarity chunk
that only matches on body text. See
[docs/hybrid-retrieval.md](../../docs/hybrid-retrieval.md#structural-relevance-boosting).

**4. BM25 reranker bug fix.** `rag/retrieval/bm25_reranker.py`: when *every* retrieved candidate
has zero keyword overlap with the query, `rerank()` previously returned `[]`, discarding a
genuinely relevant vector-only match. Now falls back to the incoming `HybridRetriever` order. See
[docs/retrieval-reranker.md](../../docs/retrieval-reranker.md).

**5. Query expansion.** New: `domain/interfaces/query_expander.py`,
`rag/query_processing/{query_expander,expansion_rules}.py`. Modified:
`services/knowledge_base/rag_retrieval_service.py` (broadens the dense embedding text and BM25
keywords only; the caller's `ProcessedQuery` and reranking both still see the original,
unexpanded question). See [docs/query-expansion.md](../../docs/query-expansion.md).

**6. Citation formatting.** `domain/entities/source_citation.py` (+ `unit` field),
`rag/citations/citation_generator.py`, `api/v1/schemas/study.py`. Citations now render
`Book -> Unit -> Section -> Pages` (e.g. "Political Science" / "Unit 2" / "Section 2.2" /
"Pages 21-23") instead of the raw normalized metadata string. See
[docs/citation-generator.md](../../docs/citation-generator.md).

**7. Answer-generation prompt tuning (TNPSC exam prep).**
`agents/study/prompting/templates.py`: `GROUNDING_INSTRUCTIONS` and `INTENT_INSTRUCTIONS` updated
to prefer textbook wording over paraphrase, preserve definitions, avoid over-summarizing, and
combine chunks only when the question requires it. `EXPLAIN`'s old "in your own words" instruction
was removed — it directly conflicted with the textbook-wording rule. No retrieval or generator-call
code changed, only instruction text. See [docs/study-agent.md](../../docs/study-agent.md).

**8. Retrieval evaluation framework.** New package `rag/evaluation/` (`metrics.py`,
`retrieval_evaluator.py`, `benchmark_loader.py`, `report_writer.py`,
`null_document_repository.py`), `domain/entities/{benchmark_question,retrieval_benchmark_result,
retrieval_benchmark_report}.py`, `scripts/retrieval_eval/run_benchmark.py` +
`sample_benchmark.jsonl`. Measures Recall@5/@10, MRR, nDCG, latency, content-type and chunk-source
distribution against a labeled question set by calling the real `IRagRetrievalPipeline`; writes a
JSON+Markdown report every run. See
[docs/retrieval-evaluation.md](../../docs/retrieval-evaluation.md).

**9. BM25 process-level cache.** New: `rag/retrieval/bm25_index_cache.py`
(`Bm25IndexCache`/`get_cached_bm25_index`), `scripts/retrieval_eval/benchmark_bm25_cache.py`.
Modified: `IVectorIndex` (+ `count()`), `ChromaVectorIndex`, `InstrumentedVectorIndex`,
`api/v1/dependencies/{study,tests}.py`. Eliminates the full-corpus-rebuild-per-request cost
(previously documented as an accepted tradeoff) by reusing the cached `BM25Index` while the
collection's chunk count is unchanged. Measured 18–51x speedup. See
[docs/bm25-caching.md](../../docs/bm25-caching.md).

**10. Retrieval configuration.** `core/config/settings.py` (+5 fields:
`retrieval_candidate_pool_size`, `retrieval_rerank_top_k`, `retrieval_rrf_k`,
`retrieval_query_expansion_enabled`, `retrieval_metadata_filtering_enabled`), `.env.example`,
`api/v1/dependencies/{study,tests}.py`. Moved previously-hardcoded constants into env-var-driven
settings; every default is unchanged from what was hardcoded before.

**Also fixed along the way:** `InstrumentedVectorIndex`/`InstrumentedKeywordIndex` were missing the
`metadata_filter` parameter added in item 2, which would have crashed the live Study Agent route —
caught and fixed before it shipped.
