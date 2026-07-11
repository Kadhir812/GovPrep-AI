from domain.entities.benchmark_question import BenchmarkQuestion
from domain.entities.processed_query import ProcessedQuery
from domain.entities.rag_retrieval_result import RagRetrievalResult
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.query_processor import IQueryProcessor
from domain.interfaces.rag_retrieval_pipeline import IRagRetrievalPipeline
from rag.evaluation.retrieval_evaluator import RetrievalEvaluator


class _FakeQueryProcessor(IQueryProcessor):
    def process(self, query: str) -> ProcessedQuery:
        return ProcessedQuery(original_query=query, normalized_query=query.lower(), keywords=tuple(query.lower().split()))


class _FakeRagRetrievalPipeline(IRagRetrievalPipeline):
    """Returns a pre-scripted chunk list keyed by the question text, so each
    test controls exactly what "retrieval" returns without touching any real
    embedding/Chroma/BM25 component."""

    def __init__(self, results_by_question: dict[str, list[ScoredChunk]]) -> None:
        self._results_by_question = results_by_question

    async def retrieve(self, processed_query: ProcessedQuery, metadata_filter=None) -> RagRetrievalResult:
        chunks = self._results_by_question.get(processed_query.original_query, [])
        return RagRetrievalResult(retrieved_chunks=tuple(chunks), citations=())


def _chunk(chunk_id: str, content_type: str = "concept", document_id: str = "doc-1") -> ScoredChunk:
    return ScoredChunk(
        chunk_id=chunk_id, text="body", metadata={"content_type": content_type, "document_id": document_id}, score=1.0
    )


async def test_perfect_retrieval_scores_maximum_on_every_metric():
    question = BenchmarkQuestion(question="Elements of State", relevant_chunk_ids=("c1",))
    pipeline = _FakeRagRetrievalPipeline({"Elements of State": [_chunk("c1")]})
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate([question])

    assert report.average_recall_at_k[5] == 1.0
    assert report.average_recall_at_k[10] == 1.0
    assert report.mean_reciprocal_rank == 1.0
    assert report.average_ndcg == 1.0


async def test_completely_missed_retrieval_scores_zero_on_every_metric():
    question = BenchmarkQuestion(question="Elements of State", relevant_chunk_ids=("c1",))
    pipeline = _FakeRagRetrievalPipeline({"Elements of State": [_chunk("unrelated_chunk")]})
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate([question])

    assert report.average_recall_at_k[5] == 0.0
    assert report.mean_reciprocal_rank == 0.0
    assert report.average_ndcg == 0.0


async def test_aggregate_metrics_average_across_multiple_questions():
    questions = [
        BenchmarkQuestion(question="q1", relevant_chunk_ids=("c1",)),  # perfect
        BenchmarkQuestion(question="q2", relevant_chunk_ids=("c2",)),  # missed entirely
    ]
    pipeline = _FakeRagRetrievalPipeline(
        {"q1": [_chunk("c1")], "q2": [_chunk("other")]}
    )
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate(questions)

    assert report.question_count == 2
    assert report.average_recall_at_k[5] == 0.5  # (1.0 + 0.0) / 2
    assert report.mean_reciprocal_rank == 0.5


async def test_content_type_distribution_aggregated_across_all_questions():
    questions = [BenchmarkQuestion(question="q1", relevant_chunk_ids=("c1",))]
    pipeline = _FakeRagRetrievalPipeline(
        {"q1": [_chunk("c1", content_type="concept"), _chunk("c2", content_type="exercise")]}
    )
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate(questions)

    assert report.content_type_distribution == {"concept": 1, "exercise": 1}


async def test_chunk_source_distribution_aggregated_by_document_id():
    questions = [BenchmarkQuestion(question="q1", relevant_chunk_ids=("c1",))]
    pipeline = _FakeRagRetrievalPipeline(
        {"q1": [_chunk("c1", document_id="book-a"), _chunk("c2", document_id="book-a"), _chunk("c3", document_id="book-b")]}
    )
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate(questions)

    assert report.chunk_source_distribution == {"book-a": 2, "book-b": 1}


async def test_missing_metadata_falls_back_to_unknown_bucket():
    chunk_with_no_metadata = ScoredChunk(chunk_id="c1", text="body", metadata={}, score=1.0)
    questions = [BenchmarkQuestion(question="q1", relevant_chunk_ids=("c1",))]
    pipeline = _FakeRagRetrievalPipeline({"q1": [chunk_with_no_metadata]})
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate(questions)

    assert report.content_type_distribution == {"unknown": 1}
    assert report.chunk_source_distribution == {"unknown": 1}


async def test_latency_is_recorded_and_aggregated():
    questions = [BenchmarkQuestion(question="q1", relevant_chunk_ids=("c1",))]
    pipeline = _FakeRagRetrievalPipeline({"q1": [_chunk("c1")]})
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate(questions)

    assert report.per_question_results[0].latency_seconds >= 0.0
    for stat in ("mean", "median", "p95", "min", "max"):
        assert stat in report.latency_seconds
        assert report.latency_seconds[stat] >= 0.0


async def test_retrieval_config_passes_through_unchanged():
    questions = [BenchmarkQuestion(question="q1", relevant_chunk_ids=("c1",))]
    pipeline = _FakeRagRetrievalPipeline({"q1": [_chunk("c1")]})
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)
    config = {"rrf_k": 60, "structural_boost_weight": 0.05}

    report = await evaluator.evaluate(questions, retrieval_config=config)

    assert report.retrieval_config == config


async def test_empty_question_list_produces_a_well_formed_empty_report():
    pipeline = _FakeRagRetrievalPipeline({})
    evaluator = RetrievalEvaluator(query_processor=_FakeQueryProcessor(), rag_retrieval_pipeline=pipeline)

    report = await evaluator.evaluate([])

    assert report.question_count == 0
    assert report.mean_reciprocal_rank == 0.0
    assert report.average_ndcg == 0.0
    assert report.per_question_results == ()
