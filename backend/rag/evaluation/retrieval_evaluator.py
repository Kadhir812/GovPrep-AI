import time
from datetime import datetime, timezone
from statistics import mean, median

from domain.entities.benchmark_question import BenchmarkQuestion
from domain.entities.retrieval_benchmark_report import RetrievalBenchmarkReport
from domain.entities.retrieval_benchmark_result import RetrievalBenchmarkResult
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.query_processor import IQueryProcessor
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline
from rag.evaluation.metrics import ndcg_at_k, recall_at_k, reciprocal_rank

DEFAULT_RECALL_KS: tuple[int, ...] = (5, 10)
DEFAULT_NDCG_K = 10


class RetrievalEvaluator:
    """Runs a labeled benchmark question set through the real, already-built
    retrieval pipeline (IRagRetrievalPipeline - the same interface
    RagRetrievalService/RagPipeline implement and Study/Test Agents already
    depend on) and produces a RetrievalBenchmarkReport. Never touches
    HybridRetriever/BM25Reranker/ChromaVectorIndex/BM25Index internals - it
    only calls the same retrieve() entry point production traffic already
    calls, so it measures exactly what a user would get, including whatever
    query expansion/structural boosting/metadata filtering that pipeline is
    already configured with."""

    def __init__(
        self,
        query_processor: IQueryProcessor,
        rag_retrieval_pipeline: IRagRetrievalPipeline,
        recall_ks: tuple[int, ...] = DEFAULT_RECALL_KS,
        ndcg_k: int = DEFAULT_NDCG_K,
    ) -> None:
        self._query_processor = query_processor
        self._rag_retrieval_pipeline = rag_retrieval_pipeline
        self._recall_ks = recall_ks
        self._ndcg_k = ndcg_k

    async def evaluate(
        self, questions: list[BenchmarkQuestion], retrieval_config: dict[str, object] | None = None
    ) -> RetrievalBenchmarkReport:
        results = [await self._evaluate_one(question) for question in questions]
        return _aggregate(results, self._recall_ks, retrieval_config or {})

    async def _evaluate_one(self, question: BenchmarkQuestion) -> RetrievalBenchmarkResult:
        processed_query = self._query_processor.process(question.question)

        start_time = time.perf_counter()
        retrieval_result = await self._rag_retrieval_pipeline.retrieve(processed_query)
        latency_seconds = time.perf_counter() - start_time

        retrieved_chunks = retrieval_result.retrieved_chunks
        retrieved_ids = tuple(chunk.chunk_id for chunk in retrieved_chunks)
        relevant_ids = set(question.relevant_chunk_ids)
        relevance_by_id = question.relevance_by_id()

        return RetrievalBenchmarkResult(
            question=question.question,
            retrieved_chunk_ids=retrieved_ids,
            latency_seconds=latency_seconds,
            recall_at_k={k: recall_at_k(retrieved_ids, relevant_ids, k) for k in self._recall_ks},
            reciprocal_rank=reciprocal_rank(retrieved_ids, relevant_ids),
            ndcg=ndcg_at_k(retrieved_ids, relevance_by_id, self._ndcg_k),
            content_type_counts=_count_by(retrieved_chunks, "content_type"),
            document_id_counts=_count_by(retrieved_chunks, "document_id"),
        )


def _count_by(chunks: tuple[ScoredChunk, ...], metadata_key: str) -> dict[str, int]:
    counts: dict[str, int] = {}
    for chunk in chunks:
        value = chunk.metadata.get(metadata_key)
        key = str(value) if value else "unknown"
        counts[key] = counts.get(key, 0) + 1
    return counts


def _merge_counts(all_counts: list[dict[str, int]]) -> dict[str, int]:
    merged: dict[str, int] = {}
    for counts in all_counts:
        for key, value in counts.items():
            merged[key] = merged.get(key, 0) + value
    return dict(sorted(merged.items(), key=lambda item: item[1], reverse=True))


def _aggregate(
    results: list[RetrievalBenchmarkResult], recall_ks: tuple[int, ...], retrieval_config: dict[str, object]
) -> RetrievalBenchmarkReport:
    question_count = len(results)
    latencies = [result.latency_seconds for result in results]

    average_recall_at_k = {
        k: (mean(result.recall_at_k[k] for result in results) if results else 0.0) for k in recall_ks
    }
    mean_reciprocal_rank = mean(result.reciprocal_rank for result in results) if results else 0.0
    average_ndcg = mean(result.ndcg for result in results) if results else 0.0

    return RetrievalBenchmarkReport(
        generated_at=datetime.now(timezone.utc).isoformat(),
        question_count=question_count,
        average_recall_at_k=average_recall_at_k,
        mean_reciprocal_rank=mean_reciprocal_rank,
        average_ndcg=average_ndcg,
        latency_seconds=_latency_stats(latencies),
        content_type_distribution=_merge_counts([result.content_type_counts for result in results]),
        chunk_source_distribution=_merge_counts([result.document_id_counts for result in results]),
        per_question_results=tuple(results),
        retrieval_config=retrieval_config,
    )


def _latency_stats(latencies: list[float]) -> dict[str, float]:
    if not latencies:
        return {"mean": 0.0, "median": 0.0, "p95": 0.0, "min": 0.0, "max": 0.0}
    sorted_latencies = sorted(latencies)
    p95_index = min(len(sorted_latencies) - 1, int(round(0.95 * (len(sorted_latencies) - 1))))
    return {
        "mean": mean(latencies),
        "median": median(latencies),
        "p95": sorted_latencies[p95_index],
        "min": min(latencies),
        "max": max(latencies),
    }
