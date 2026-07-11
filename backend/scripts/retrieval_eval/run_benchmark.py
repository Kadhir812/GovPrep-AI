"""Run a labeled benchmark question set through the real retrieval pipeline
(Chroma vector search + BM25 + RRF + structural boost + query expansion +
BM25 reranker - whatever RagRetrievalService is already configured with,
completely unmodified by this script) and write a report.

Does not touch Postgres - citations aren't needed for scoring, so a
NullDocumentRepository stands in (see rag/evaluation/null_document_repository.py).

Benchmark file format (JSONL, one question per line):
    {"question": "What are the essential elements of a State?",
     "relevant_chunk_ids": ["<chunk-uuid-1>", "<chunk-uuid-2>"]}

Find real chunk ids for a benchmark with:
    python scripts/check_chroma_chunks.py --limit 50

scripts/retrieval_eval/sample_benchmark.jsonl is a template showing the
shape - its chunk ids are placeholders, not real ground truth; replace them
with ids from your own ingested corpus before treating results as
meaningful.

Usage:
    python scripts/retrieval_eval/run_benchmark.py --benchmark path/to/benchmark.jsonl
    python scripts/retrieval_eval/run_benchmark.py --benchmark path/to/benchmark.jsonl --out tmp/retrieval_eval/benchmark_reports
"""

import argparse
import asyncio
import sys
from datetime import datetime, timezone
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parents[2]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from core.config.settings import get_settings
from rag.citations.citation_generator import CitationGenerator
from rag.embeddings.embedding_service_factory import build_embedding_service
from rag.evaluation.benchmark_loader import load_benchmark_questions
from rag.evaluation.null_document_repository import NullDocumentRepository
from rag.evaluation.report_writer import write_report
from rag.evaluation.retrieval_evaluator import DEFAULT_NDCG_K, DEFAULT_RECALL_KS, RetrievalEvaluator
from rag.query_processing.query_expander import QueryExpander
from rag.query_processing.query_processor import QueryProcessor
from rag.retrieval.bm25_index import BM25Index
from rag.retrieval.bm25_reranker import BM25Reranker
from rag.retrieval.hybrid_retriever import DEFAULT_CANDIDATE_POOL_SIZE, DEFAULT_RRF_K, DEFAULT_STRUCTURAL_BOOST_WEIGHT, HybridRetriever
from rag.retrieval.vector_index import ChromaVectorIndex
from services.knowledge_base.rag_retrieval_service import (
    DEFAULT_RERANK_TOP_K,
    DEFAULT_RETRIEVAL_TOP_K,
    RagRetrievalService,
)

_DEFAULT_OUT_DIR = BACKEND_DIR / "tmp" / "retrieval_eval" / "benchmark_reports"


def _build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--benchmark", required=True, type=Path, help="Path to a benchmark JSONL file.")
    parser.add_argument("--out", type=Path, default=_DEFAULT_OUT_DIR, help="Report output directory.")
    parser.add_argument("--run-id", default=None, help="Report filename stem (default: UTC timestamp).")
    parser.add_argument("--retrieval-top-k", type=int, default=DEFAULT_RETRIEVAL_TOP_K)
    parser.add_argument(
        "--rerank-top-k",
        type=int,
        default=max(DEFAULT_RERANK_TOP_K, max(DEFAULT_RECALL_KS), DEFAULT_NDCG_K),
        help="Higher than the production default so Recall@10/nDCG@10 aren't capped by too few reranked results.",
    )
    parser.add_argument("--recall-ks", default=",".join(str(k) for k in DEFAULT_RECALL_KS), help="Comma-separated k values, e.g. '5,10'.")
    parser.add_argument("--ndcg-k", type=int, default=DEFAULT_NDCG_K)
    parser.add_argument("--candidate-pool-size", type=int, default=DEFAULT_CANDIDATE_POOL_SIZE)
    parser.add_argument("--rrf-k", type=int, default=DEFAULT_RRF_K)
    parser.add_argument("--structural-boost-weight", type=float, default=DEFAULT_STRUCTURAL_BOOST_WEIGHT)
    parser.add_argument("--no-query-expansion", action="store_true", help="Disable query expansion for this run.")
    return parser


async def _run(args: argparse.Namespace) -> int:
    settings = get_settings()
    questions = load_benchmark_questions(args.benchmark.resolve())
    if not questions:
        print(f"No questions found in {args.benchmark}")
        return 1

    recall_ks = tuple(int(k) for k in args.recall_ks.split(","))

    vector_index = ChromaVectorIndex(persist_dir=settings.chroma_persist_dir, collection_name=settings.chroma_collection_name)
    indexed_chunks = vector_index.get_all()
    keyword_index = BM25Index(corpus=indexed_chunks)

    retriever = HybridRetriever(
        vector_index=vector_index,
        keyword_index=keyword_index,
        candidate_pool_size=args.candidate_pool_size,
        rrf_k=args.rrf_k,
        structural_boost_weight=args.structural_boost_weight,
    )
    query_expander = QueryExpander(expansion_rules={} if args.no_query_expansion else None)

    retrieval_service = RagRetrievalService(
        embedding_service=build_embedding_service(settings),
        retriever=retriever,
        reranker=BM25Reranker(),
        citation_generator=CitationGenerator(),
        document_repository=NullDocumentRepository(),
        query_expander=query_expander,
        retrieval_top_k=args.retrieval_top_k,
        rerank_top_k=args.rerank_top_k,
    )

    evaluator = RetrievalEvaluator(
        query_processor=QueryProcessor(),
        rag_retrieval_pipeline=retrieval_service,
        recall_ks=recall_ks,
        ndcg_k=args.ndcg_k,
    )

    retrieval_config = {
        "retrieval_top_k": args.retrieval_top_k,
        "rerank_top_k": args.rerank_top_k,
        "candidate_pool_size": args.candidate_pool_size,
        "rrf_k": args.rrf_k,
        "structural_boost_weight": args.structural_boost_weight,
        "query_expansion_enabled": not args.no_query_expansion,
        "chroma_collection_name": settings.chroma_collection_name,
        "indexed_chunk_count": len(indexed_chunks),
    }

    print(f"Evaluating {len(questions)} question(s) against {retrieval_config['indexed_chunk_count']} indexed chunk(s)...")
    report = await evaluator.evaluate(questions, retrieval_config=retrieval_config)

    run_id = args.run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    paths = write_report(report, args.out.resolve(), run_id)

    print(f"Recall@{recall_ks}: { {k: round(v, 4) for k, v in report.average_recall_at_k.items()} }")
    print(f"MRR: {report.mean_reciprocal_rank:.4f}   nDCG@{args.ndcg_k}: {report.average_ndcg:.4f}")
    print(f"Latency (s): {({k: round(v, 4) for k, v in report.latency_seconds.items()})}")
    print(f"Report written: {paths['json']}")
    print(f"Report written: {paths['markdown']}")
    return 0


def main() -> int:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    args = _build_arg_parser().parse_args()
    return asyncio.run(_run(args))


if __name__ == "__main__":
    raise SystemExit(main())
