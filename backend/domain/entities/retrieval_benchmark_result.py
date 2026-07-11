from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class RetrievalBenchmarkResult:
    """Per-question outcome of running one BenchmarkQuestion through the
    live retrieval pipeline (IRagRetrievalPipeline) - the raw material an
    aggregate RetrievalBenchmarkReport is built from."""

    question: str
    retrieved_chunk_ids: tuple[str, ...]
    latency_seconds: float
    recall_at_k: dict[int, float]
    reciprocal_rank: float
    ndcg: float
    content_type_counts: dict[str, int]
    document_id_counts: dict[str, int]
