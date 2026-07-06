from prometheus_client import Counter, Gauge, Histogram

study_requests_total = Counter(
    "study_requests_total",
    "Total number of Study Agent requests received",
)

study_success_total = Counter(
    "study_success_total",
    "Total number of Study Agent requests that completed successfully",
)

study_failure_total = Counter(
    "study_failure_total",
    "Total number of Study Agent requests that raised an error",
)

study_agent_latency_seconds = Histogram(
    "study_agent_latency_seconds",
    "End-to-end latency of a Study Agent request",
)

study_average_confidence = Gauge(
    "study_average_confidence",
    "Running average confidence score across all successful Study Agent answers",
)

study_citations_per_answer = Histogram(
    "study_citations_per_answer",
    "Number of citations included in each Study Agent answer",
    buckets=(0, 1, 2, 3, 5, 8, 13, 21),
)

_confidence_sum = 0.0
_confidence_count = 0


def record_confidence(confidence_score: float) -> None:
    """Updates study_average_confidence as a running mean over every
    successful answer's confidence score. A Gauge can only ever hold the
    latest sample set into it, so the mean has to be accumulated here rather
    than by setting the raw per-request score."""
    global _confidence_sum, _confidence_count
    _confidence_sum += confidence_score
    _confidence_count += 1
    study_average_confidence.set(_confidence_sum / _confidence_count)
