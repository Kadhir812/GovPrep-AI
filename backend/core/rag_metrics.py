from prometheus_client import Counter, Gauge, Histogram

rag_queries_total = Counter(
    "rag_queries_total",
    "Total number of Agentic RAG queries handled by the Study Agent pipeline",
)

rag_query_latency_seconds = Histogram(
    "rag_query_latency_seconds",
    "End-to-end latency of one Agentic RAG query (query processing through answer generation)",
)

rag_bm25_latency_seconds = Histogram(
    "rag_bm25_latency_seconds",
    "Latency of the BM25 keyword search stage",
)

rag_vector_search_latency_seconds = Histogram(
    "rag_vector_search_latency_seconds",
    "Latency of the vector (ChromaDB) search stage",
)

rag_reranker_latency_seconds = Histogram(
    "rag_reranker_latency_seconds",
    "Latency of the reranking stage",
)

rag_llm_latency_seconds = Histogram(
    "rag_llm_latency_seconds",
    "Latency of the LLM answer-generation stage",
)

rag_chunks_retrieved = Gauge(
    "rag_chunks_retrieved",
    "Number of chunks returned by the most recent reranking stage",
)

rag_grounding_failures_total = Counter(
    "rag_grounding_failures_total",
    "Total number of generated answers flagged as not grounded in sufficient retrieved evidence",
)
