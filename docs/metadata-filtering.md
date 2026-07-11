# Knowledge Base — Metadata-Aware Retrieval

Lets retrieval be optionally scoped by chunk metadata (e.g. `content_type=concept`) instead of
always scanning the entire indexed corpus. Backend-independent by design — no Chroma syntax
appears anywhere except inside `ChromaVectorIndex` itself. Fully optional: every method's
`metadata_filter` parameter defaults to `None`, and `None` means exactly what it always meant
(no filtering), so this is additive, not a behavior change to any existing caller.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entity | `backend/domain/entities/metadata_filter.py` | `MetadataFilter` — `equals` (exact match) + `is_in` (value in tuple), AND across entries, plus `.matches()`, `.is_empty()`, `.without(key)` |
| Domain interface | `backend/domain/interfaces/filter_builder.py` | `IFilterBuilder` — `build(processed_query, intent_prediction, document_ids=None) -> MetadataFilter \| None` |
| Builder | `backend/agents/study/retrieval/filter_builder.py` | `FilterBuilder` — the only thing allowed to construct a `MetadataFilter` |
| Null builder | `backend/agents/study/retrieval/null_filter_builder.py` | `NullFilterBuilder` — skips derived (content_type) filtering, but still honors explicit `document_ids` scoping |
| Keyword data | `backend/agents/study/retrieval/content_type_keywords.py` | `DEFAULT_GLOSSARY_KEYWORDS`, `DEFAULT_EXERCISE_KEYWORDS` — pluggable, same pattern as `DEFAULT_ABBREVIATIONS` |
| Retrieval threading | `domain/interfaces/{vector_index,keyword_index,retriever,rag_retrieval_pipeline}.py` | Every `search()`/`retrieve()` gained an optional `metadata_filter: MetadataFilter \| None = None`, appended last for backward compatibility |
| Chroma translation | `backend/rag/retrieval/vector_index.py` | `_to_chroma_where()` — the only place Chroma's `where`/`$and` syntax exists |
| BM25 application | `backend/rag/retrieval/bm25_index.py` | `BM25Index.search()` calls `metadata_filter.matches(chunk.metadata)` per candidate |

## `MetadataFilter`

```python
from domain.entities.metadata_filter import MetadataFilter

metadata_filter = MetadataFilter(equals={"content_type": "concept"})
metadata_filter.matches({"content_type": "concept", "unit": "unit_2"})  # True

# OR within one key (e.g. user-selected books), AND with everything else:
scoped = MetadataFilter(equals={"content_type": "concept"}, is_in={"document_id": ("id-a", "id-b")})
scoped.without("content_type")  # -> MetadataFilter(is_in={"document_id": ("id-a", "id-b")})
```

`equals` is interpreted as AND-of-equality: every key/value pair must match. `is_in` entries match
when the chunk's value is any of the listed values (OR within the key, AND with all other
entries) — added for multi-book scoping, where the Study page lets the user check several books
and retrieval must match `document_id IN (selected)`. `.without(key)` returns the filter minus one
constraint (or `None` if nothing remains) so a caller can relax a derived constraint while keeping
explicit scoping. Reuses the exact flat `dict[str, str | int | float | bool]` value shape chunk
metadata already has (`build_chunk_metadata()`,
[embedding-service.md](embedding-service.md#chunk-metadata)) — no backend operators
(`$eq`/`$and`/`$in`) leak into this type.

## Threading through the retrieval path

Exactly four interfaces changed, each gaining `metadata_filter: MetadataFilter | None = None` as
the last parameter: `IVectorIndex.search()`, `IKeywordIndex.search()`, `IRetriever.retrieve()`,
`IRagRetrievalPipeline.retrieve()`. `HybridRetriever.retrieve()` forwards the identical
`MetadataFilter` instance to both `IVectorIndex.search()` and `IKeywordIndex.search()`, so vector
and keyword search are always scoped identically. `IReranker`/`IEmbeddingService`/`IQueryProcessor`
were deliberately left untouched — reranking works over an already-filtered candidate list, and a
filter is a retrieval-time concern the query processor has no reason to know about.

- **Chroma** (`ChromaVectorIndex._to_chroma_where`): a single-field filter passes through as
  `{"field": value}`; multiple fields combine via the explicit `$and` operator this chromadb
  version (0.5.23) requires for that case (`where` must have exactly one top-level key). `is_in`
  entries map to Chroma's native `$in` operator.
- **BM25** (`BM25Index.search`): iterates the *entire* ranked list (not just the first `top_k`)
  and skips non-matching chunks via `metadata_filter.matches()`, so a filtered-out candidate never
  consumes a `top_k` slot that a matching, lower-ranked chunk could have filled.

Verified: real in-memory Chroma collection and real `BM25Index`, same 4-chunk corpus, indexed into
both — no filter / empty filter / single-field / multi-field-AND / non-matching / `is_in` /
`equals`+`is_in` filters all produce **identical** result-id sets across both engines, proving the
native `where` translation and the Python predicate agree. `document_id` `$in` scoping was also
verified against the real persisted collection (2,865 chunks, 3 documents): scoping to one book
returns only that book's chunks, an unknown id returns zero.

## `FilterBuilder` — deriving a filter from intent

`FilterBuilder.build(processed_query, intent_prediction) -> MetadataFilter | None` — deterministic,
no LLM. Checked in this order:

1. **Glossary keywords** (`glossary`, `meaning of`, `define`, `definition`, `term`, `terminology`,
   `vocabulary`) matched against `processed_query.normalized_query` (not `.keywords` — the keyword
   extractor deliberately strips `define`/`explain`/`describe` as instructional stopwords, see
   [query-processing.md](query-processing.md), which would silently break this if it read
   `.keywords` instead) → `content_type=glossary`.
2. **Exercise keywords** (`exercise`, `mcq`, `multiple choice`, `quiz`, `practice question`, ...) →
   `content_type=exercise`.
3. Otherwise, **intent-based default**: `EXPLAIN`/`COMPARE`/`EXAMPLE`/`SUMMARIZE` all map to
   `content_type=concept` (one shared branch, not a 4-way switch).
4. **Exception**: if `intent_prediction.confidence <= 0.0` (the classifier's total-fallback case —
   nothing matched at all) and neither glossary nor exercise fired either, returns `None` rather
   than forcing `concept` — the classifier genuinely has no evidence, so narrowing retrieval risks
   hiding a valid glossary/exercise answer for an oddly-phrased question. This is why `IFilterBuilder`
   takes an `IntentPrediction` (with confidence), not a bare `Intent`.

Never hardcodes a textbook-specific keyword — the *mechanism* is generic; only the default
keyword tables are Political-Science-flavored (this project's current subject), fully swappable
per subject via constructor injection.

**Explicit scoping** (`document_ids`, `subjects`): `build()`'s third/fourth parameters carry the
user's selected books and subjects (the Study page's two dropdowns) — caller-supplied input, not
query-derived, which is why they're arguments rather than detection logic. Every branch above
merges them into its result as `is_in={"document_id": (...), "subject": (...)}` — including
branch 4, which then returns a scope-only filter instead of `None`, and including
`NullFilterBuilder` (disabling the setting turns off the content-type *heuristic*, never the
user's own selection). Subject values are normalized (`normalize_subjects`) to the lowercase form
ingestion stores. The glossary-empty fallback in `AgenticRagRetrieval` retries with
`metadata_filter.without("content_type")` rather than `None`, so the retry relaxes only the
derived constraint and never answers from material the user excluded.

**Subject catalog** (`GET /study/subjects`): the selector's options come from
`services/knowledge_base/subject_catalog.py` — distinct non-empty `subject` values in the Chroma
collection, cached per process and rescanned only when the chunk count changes (same pattern as
`bm25_index_cache.py`). Books ingested before subject metadata existed contribute nothing until
re-ingested or backfilled (`scripts/backfill_subject_metadata.py` — metadata-only, single-subject
books only; restart the server afterwards, the count-keyed caches can't see a pure metadata
update).

## Wiring

`AgenticRagRetrieval` (Study Agent) takes `filter_builder: IFilterBuilder`, calls `build()`, and
forwards the result to `IRagRetrievalPipeline.retrieve(processed_query, metadata_filter=...)` — it
never constructs a `MetadataFilter` itself. `StudyAgentPipeline.run()` calls
`intent_classifier.classify_with_confidence()` (see [study-agent.md](study-agent.md)) to obtain the
`IntentPrediction` `FilterBuilder` needs. The Test Agent's retrieval path has no filter builder at
all — metadata filtering was never wired there.

`document_ids` reaches the pipeline from two entry points: `POST /study/query` accepts an optional
`document_ids: list[UUID]` (stringified once at the route boundary — chunk metadata stores
`document_id` as a string), and the orchestrator path reads
`GraphState["metadata"]["document_ids"]` in `graphs/study_graph.py` (the frontend Study page goes
through `/orchestrator/query`, passing the checked books in the request's `metadata` dict).
Absent/empty means unscoped — the selector narrows on request, never by default.

Toggled via `Settings.retrieval_metadata_filtering_enabled` (`RETRIEVAL_METADATA_FILTERING_ENABLED`
env var, default `true`): `False` swaps `FilterBuilder()` for `NullFilterBuilder()` (always returns
`None`) in `api/v1/dependencies/study.py` — same `IFilterBuilder` interface, so nothing else
changes.

## Known gaps / next steps

- `content_type` (derived) plus `document_id`/`subject` (explicit, user-selected) are the only
  filters applied today. `unit`/`section` are structurally supported (more `equals` entries, no
  interface change needed) but not yet derived by `FilterBuilder` — nothing detects "restrict to
  this unit" from a question yet. Nothing *derives* subject from the query either (a question
  about "ancient civilizations" isn't auto-scoped to History) — subject filtering is
  user-selected only, deliberately, after the content-type filter's RAG-2 lesson.
- Reranking always runs against the *filtered* candidate pool it's handed — there's no way to
  rerank without the same filter that scoped retrieval.
