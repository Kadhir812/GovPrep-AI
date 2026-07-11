from dataclasses import dataclass, field

from domain.entities.retrieval_benchmark_result import RetrievalBenchmarkResult


@dataclass(frozen=True, slots=True)
class RetrievalBenchmarkReport:
    """Aggregate result of one full benchmark run - what gets written to a
    report file. `retrieval_config` records the tuning knobs the run used
    (e.g. candidate_pool_size, rrf_k, structural_boost_weight, top_k values)
    so two reports from different runs can be compared meaningfully, which
    is the whole point of this framework: making a future retrieval change's
    effect measurable rather than anecdotal."""

    generated_at: str
    question_count: int
    average_recall_at_k: dict[int, float]
    mean_reciprocal_rank: float
    average_ndcg: float
    latency_seconds: dict[str, float]
    content_type_distribution: dict[str, int]
    chunk_source_distribution: dict[str, int]
    per_question_results: tuple[RetrievalBenchmarkResult, ...]
    retrieval_config: dict[str, object] = field(default_factory=dict)
