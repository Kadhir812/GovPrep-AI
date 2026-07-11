import time

from agents.study.models.response import StudyAgentResponse
from agents.study.study_agent_pipeline import StudyAgentPipeline
from core.rag_metrics import rag_queries_total, rag_query_latency_seconds
from core.study_metrics import (
    record_confidence,
    study_agent_latency_seconds,
    study_citations_per_answer,
    study_failure_total,
    study_requests_total,
    study_success_total,
)


class InstrumentedStudyAgentPipeline:
    """Prometheus decorator around a StudyAgentPipeline: counts queries into
    rag_queries_total/study_requests_total, times the whole run() call into
    rag_query_latency_seconds/study_agent_latency_seconds, and - on success -
    records study_success_total, the running study_average_confidence, and
    study_citations_per_answer. Any exception increments study_failure_total
    and is re-raised unchanged, without altering the wrapped pipeline's
    behavior."""

    def __init__(self, inner: StudyAgentPipeline) -> None:
        self._inner = inner

    async def run(
        self,
        question: str,
        document_ids: tuple[str, ...] | None = None,
        subjects: tuple[str, ...] | None = None,
    ) -> StudyAgentResponse:
        rag_queries_total.inc()
        study_requests_total.inc()
        start_time = time.perf_counter()
        try:
            response = await self._inner.run(question, document_ids=document_ids, subjects=subjects)
        except Exception:
            study_failure_total.inc()
            raise
        else:
            study_success_total.inc()
            record_confidence(response.confidence_score)
            study_citations_per_answer.observe(len(response.citations))
            return response
        finally:
            elapsed = time.perf_counter() - start_time
            rag_query_latency_seconds.observe(elapsed)
            study_agent_latency_seconds.observe(elapsed)
