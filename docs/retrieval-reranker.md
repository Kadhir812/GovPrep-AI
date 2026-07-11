# Knowledge Base — Retrieval Reranker

Re-scores an already-retrieved candidate list against the query and returns the top 5, sorted
descending. No LLM call — reranking is a second, narrower BM25 pass, not a generative judgment.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain interface | `backend/domain/interfaces/reranker.py` | `IReranker` — `rerank(query, chunks, top_k=5) -> list[ScoredChunk]` |
| Shared tokenizer | `backend/rag/retrieval/tokenizer.py` | `tokenize` — extracted from `bm25_index.py` so both modules share one tokenization rule |
| Reranker | `backend/rag/retrieval/bm25_reranker.py` | `BM25Reranker` — the initial `IReranker` implementation |

Input is a `ProcessedQuery` (see [query-processing.md](query-processing.md)) and a
`list[ScoredChunk]` — typically [hybrid-retrieval.md](hybrid-retrieval.md)'s output, but
`BM25Reranker` doesn't know or care where the candidates came from. Output is
`list[ScoredChunk]`, same `{chunk_id, text, metadata, score}` shape as retrieval, at most `top_k`
items, sorted descending by `score`.

## Usage

```python
from rag.retrieval.bm25_reranker import BM25Reranker

reranker = BM25Reranker()
top_5 = reranker.rerank(processed_query, retrieved_chunks, top_k=5)
```

## Why re-run BM25 instead of trusting the retrieval score

`HybridRetriever`'s output score is a Reciprocal Rank Fusion value (see
[hybrid-retrieval.md](hybrid-retrieval.md#why-reciprocal-rank-fusion)) computed from *rank
position* across the whole corpus, not a direct measure of query-chunk relevance. Reranking
re-scores the same small candidate set with a fresh BM25 pass whose IDF statistics are computed
**only over those candidates**, not the whole book. That's a genuinely different signal, not a
restatement of the fusion score: a term that's common across an entire textbook (and therefore
gets a low, unhelpful IDF during initial corpus-wide retrieval) can be rare and highly
discriminating *within one small candidate set*, so scoped re-scoring can separate near-tied
candidates that the initial retrieval couldn't.

This was confirmed directly: querying "What are Fundamental Rights?" against a candidate set
containing both a Fundamental Rights chunk and a Fundamental Duties chunk, the two arrived from
`HybridRetriever` almost tied (`0.0328` vs `0.0323` fused score). `BM25Reranker` separated them
clearly (`1.7566` vs `0.5217`) because "rights" is rare within that specific candidate set even
though "fundamental" appears in both.

## Modularity

`IReranker` is the only thing any caller depends on — never `BM25Reranker` directly. Swapping in
a different reranking strategy later (a cross-encoder model, an LLM-based judge, a different
lexical method) means writing one new class satisfying `rerank(query, chunks, top_k) ->
list[ScoredChunk]`; nothing that calls a reranker needs to change. This was verified directly: a
throwaway `IdentityReranker` (returns the input truncated to `top_k`, no scoring at all) was
substituted in with zero changes anywhere else.

## Edge cases

- Empty `chunks` → `[]`.
- `query.keywords` empty (e.g. a query that was only stopwords) → there's no lexical basis to
  re-score anything, so the input order is preserved, truncated to `top_k`, rather than reshuffled
  arbitrarily.
- `top_k <= 0` → `[]`.
- Candidates with a BM25 score of `0` (no lexical overlap with the query at all) are dropped from
  the *rescored* set, even if fewer than `top_k` candidates remain as a result. This was fixed after
  [rag-pipeline.md](rag-pipeline.md#bug-found-and-fixed-while-verifying-this-pipeline) surfaced it
  during end-to-end testing: with a small candidate pool, `rerank()` originally padded its output
  up to `top_k` with zero-relevance chunks just because there weren't enough better candidates to
  displace them — e.g. asking for the top 3 of a 3-chunk pool returned a chunk with zero shared
  keywords alongside two genuinely relevant ones. Matches the same score-floor behavior
  `BM25Index.search()` (initial retrieval) already had.
- **Total keyword-overlap failure now falls back to the incoming order, never returns `[]`.** A
  second bug, found later: if query keywords exist but *every* candidate has zero lexical overlap
  with them (e.g. a genuine vector-only match — see hybrid-retrieval.md's own "zero shared
  keywords" verified example, "body that organizes voting..." matching the Election Commission
  chunk with no literal term overlap at all), the score-`0` filter above emptied the *entire* list,
  silently discarding a semantically relevant `HybridRetriever` result. Fixed: when the
  keyword-overlap filter leaves nothing to rank, `rerank()` now returns `chunks[:top_k]` — the
  original incoming order — instead of `[]`. Scoped precisely to the *total*-failure case; partial
  overlap (some candidates match, some don't) is unchanged from the bullet above. Logs at `DEBUG`
  (`rag.retrieval.bm25_reranker`) when this fallback triggers.

## Dependencies

Reuses `rank_bm25` (already added for [hybrid-retrieval.md](hybrid-retrieval.md)) — no new
dependency for this stage.

## Known gaps / next steps

- Not wired into any pipeline or API route yet — a caller currently has to chain
  `HybridRetriever.retrieve()` → `BM25Reranker.rerank()` manually.
- `BM25Reranker` is a lexical method; it cannot rank two candidates that share no lexical overlap
  with the query at all (both get score `0` and keep their relative input order via Python's
  stable sort) — a semantic (embedding-based) or cross-encoder reranker would handle that case
  differently. Given the "no LLM" constraint and this project's dependency-light history (no
  `rank_bm25`-scale ML runtime added beyond what hybrid retrieval already required), that tradeoff
  was accepted rather than adding a heavy cross-encoder dependency (e.g. `sentence-transformers` +
  PyTorch) for this stage.
