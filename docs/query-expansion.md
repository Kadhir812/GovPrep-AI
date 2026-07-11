# Knowledge Base — Query Expansion

Deterministically broadens BM25 and dense (vector) retrieval with related terms for important
subject terms in the query — e.g. "State" → government/population/territory/sovereignty/nation —
without ever changing the user's own question. No LLM; a keyword-table lookup.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain interface | `backend/domain/interfaces/query_expander.py` | `IQueryExpander` — `expand(processed_query) -> tuple[str, ...]` |
| Data | `backend/rag/query_processing/expansion_rules.py` | `DEFAULT_EXPANSION_RULES: dict[str, tuple[str, ...]]` — pluggable, same pattern as `DEFAULT_ABBREVIATIONS` |
| Expander | `backend/rag/query_processing/query_expander.py` | `QueryExpander` |
| Integration | `backend/services/knowledge_base/rag_retrieval_service.py` | `RagRetrievalService.retrieve()` — the only place expansion is applied |

## Usage

```python
from rag.query_processing.query_expander import QueryExpander

expander = QueryExpander()  # or QueryExpander(expansion_rules={"economy": ("inflation", "gdp")})
result = expander.expand(processed_query)  # processed_query.keywords = ("state",)

result  # ("government", "population", "territory", "sovereignty", "nation")
```

For each keyword already in `processed_query.keywords`, looks it up (case-insensitive) in the
expansion table; collects related terms across all matched keywords, deduping against each other
and against anything already literally in the query. `expansion_rules={}` disables expansion
entirely (every lookup misses) — the mechanism `retrieval_query_expansion_enabled=False` relies on
(see below), and also how `scripts/retrieval_eval/run_benchmark.py --no-query-expansion` works.

`DEFAULT_EXPANSION_RULES` ships with `state`, `democracy`, `rights`, `constitution`, `federalism`,
`justice` — Political-Science-flavored (this project's current textbook subject) but fully
replaceable per subject via the constructor; the expansion *mechanism* has no subject-specific
logic.

## Where expansion is actually used — only inside `RagRetrievalService.retrieve()`

- **Dense retrieval**: builds a *separate* string —
  `f"{processed_query.normalized_query} {' '.join(expansion_terms)}"` — passed to
  `embedding_service.embed_query()` instead of the bare normalized query.
  `processed_query.normalized_query` itself is never touched.
- **BM25**: tokenizes each expansion phrase (reusing the shared `rag/retrieval/tokenizer.py`) and
  builds a **new** `ProcessedQuery` via `dataclasses.replace(processed_query, keywords=...)` — same
  `original_query`/`normalized_query`, only `.keywords` extended — passed to
  `IRetriever.retrieve()`. `HybridRetriever` reads `.keywords` for BM25 but never touches
  `.original_query`/`.normalized_query`, so no retrieval interface needed to change.
- **Reranking is deliberately excluded**: `BM25Reranker.rerank()` always receives the *original*,
  unexpanded `processed_query` — the task this shipped under named "BM25 and Dense Retrieval," not
  reranking, and reranking's job is judging literal relevance to what the user actually typed, not
  broadened recall.

The caller's own `processed_query` reference is never mutated — a new, separate object/string is
built only for the retrieval call, then discarded; the same original object still flows to
reranking, citations, and prompt building.

## Configuration

`Settings.retrieval_query_expansion_enabled` (`RETRIEVAL_QUERY_EXPANSION_ENABLED` env var, default
`true`, matching the prior always-on behavior). `False` constructs
`QueryExpander(expansion_rules={})` instead of `QueryExpander()` in both
`api/v1/dependencies/study.py` and `api/v1/dependencies/tests.py`.

## Known gaps / next steps

- `RagRetrievalService.retrieve()`'s `query_expander: IQueryExpander` is a required constructor
  parameter (no internal default) — matches this codebase's convention that collaborators are
  always explicit, but means every construction site (including `RagPipeline`, which builds a
  `RagRetrievalService` internally) had to be threaded, not just the two DI files.
- Expansion terms are looked up per single-token keyword only; a query wouldn't match a
  multi-word table key even if one existed (today's table only has single-word keys, so this
  doesn't bite yet).
