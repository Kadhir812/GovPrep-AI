"""Performance benchmark for the process-level BM25 index cache
(rag/retrieval/bm25_index_cache.py): compares the old per-request rebuild
behavior (a full corpus fetch + a fresh BM25Okapi construction on every
simulated request) against the cached path (checked-and-reused across
requests, rebuilt only when the collection's chunk count changes).

Uses a synthetic in-memory corpus, not real Chroma - this isolates exactly
the cost this optimization targets (the redundant get_all() fetch + BM25Okapi
build), without also measuring unrelated Chroma/disk I/O.

Usage:
    python scripts/retrieval_eval/benchmark_bm25_cache.py
    python scripts/retrieval_eval/benchmark_bm25_cache.py --chunk-count 1500 --requests 50
"""

import argparse
import sys
import time
from pathlib import Path
from statistics import mean

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from domain.entities.indexed_chunk import IndexedChunk
from domain.interfaces.vector_index import IVectorIndex
from rag.retrieval.bm25_index import BM25Index
from rag.retrieval.bm25_index_cache import Bm25IndexCache

_SAMPLE_SENTENCES = (
    "A State is generally understood to have population, territory, government and sovereignty.",
    "Fundamental Rights are guaranteed by the Constitution and are enforceable in courts of law.",
    "Directive Principles of State Policy guide governance but are not directly enforceable.",
    "The Election Commission of India supervises and controls the electoral process nationwide.",
    "Federalism divides powers between the Union and the States through the Union, State, and Concurrent Lists.",
    "Political parties organize public opinion and contest elections to form governments.",
    "Democracy can be direct, where citizens vote on issues, or representative, through elected officials.",
    "Secularism in the Indian context means equal respect for all religions, not the absence of religion.",
)


class _InMemoryVectorIndex(IVectorIndex):
    """A minimal, real (non-mocked) IVectorIndex over a plain Python list -
    stands in for ChromaVectorIndex so this benchmark measures BM25 rebuild
    cost specifically, not Chroma I/O."""

    def __init__(self, chunks: list[IndexedChunk]) -> None:
        self._chunks = chunks

    def search(self, query_embedding, top_k, metadata_filter=None):
        return []

    def get_all(self) -> list[IndexedChunk]:
        return list(self._chunks)

    def count(self) -> int:
        return len(self._chunks)


def _build_corpus(chunk_count: int) -> list[IndexedChunk]:
    return [
        IndexedChunk(
            id=f"chunk-{i}",
            text=f"{_SAMPLE_SENTENCES[i % len(_SAMPLE_SENTENCES)]} (section reference {i})",
            metadata={"content_type": "concept"},
        )
        for i in range(chunk_count)
    ]


def _time_uncached_requests(vector_index: _InMemoryVectorIndex, request_count: int) -> list[float]:
    """Simulates the pre-optimization behavior: every request independently
    calls get_all() and constructs a brand-new BM25Index."""
    timings: list[float] = []
    for _ in range(request_count):
        start = time.perf_counter()
        BM25Index(corpus=vector_index.get_all())
        timings.append(time.perf_counter() - start)
    return timings


def _time_cached_requests(vector_index: _InMemoryVectorIndex, request_count: int) -> list[float]:
    """Simulates the cached behavior: the first request builds, every
    subsequent request (collection unchanged) reuses the cached instance."""
    cache = Bm25IndexCache()
    timings: list[float] = []
    for _ in range(request_count):
        start = time.perf_counter()
        cache.get_or_build(vector_index, "benchmark-collection")
        timings.append(time.perf_counter() - start)
    return timings


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--chunk-count", type=int, default=800, help="Synthetic corpus size (default: 800).")
    parser.add_argument("--requests", type=int, default=20, help="Simulated request count per scenario (default: 20).")
    return parser


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    args = _build_arg_parser().parse_args()
    vector_index = _InMemoryVectorIndex(_build_corpus(args.chunk_count))

    uncached_timings = _time_uncached_requests(vector_index, args.requests)
    cached_timings = _time_cached_requests(vector_index, args.requests)

    uncached_total = sum(uncached_timings)
    cached_total = sum(cached_timings)
    # The cache's own first request still pays the full rebuild cost -
    # everything after it is a cheap count-check + reuse.
    cached_first, cached_rest = cached_timings[0], cached_timings[1:]

    print(f"Corpus size: {args.chunk_count} chunks   Simulated requests: {args.requests}")
    print()
    print(f"{'Scenario':<32}{'Total (s)':>12}{'Mean/request (s)':>20}")
    print(f"{'No cache (rebuild every time)':<32}{uncached_total:>12.4f}{mean(uncached_timings):>20.6f}")
    print(f"{'With cache (this change)':<32}{cached_total:>12.4f}{mean(cached_timings):>20.6f}")
    print()
    print(f"Cache first request (cold build): {cached_first:.6f}s")
    if cached_rest:
        print(f"Cache subsequent requests (reused, mean): {mean(cached_rest):.6f}s")
        if mean(cached_rest) > 0:
            print(f"Reuse speedup vs. rebuilding every time: {mean(uncached_timings) / mean(cached_rest):.1f}x")
    if cached_total > 0:
        print(f"Overall speedup across {args.requests} requests: {uncached_total / cached_total:.1f}x")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
