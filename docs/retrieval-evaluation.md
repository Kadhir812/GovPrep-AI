# Knowledge Base — Retrieval Evaluation Framework

Measures retrieval quality against a labeled benchmark question set — Recall@5, Recall@10, MRR,
nDCG, end-to-end retrieval latency, content-type distribution, and chunk-source (document)
distribution — and writes a report after every run. Never touches retrieval internals: it calls
the same `IRagRetrievalPipeline.retrieve()` entry point Study/Test Agents already use, so it
measures real production behavior (query expansion, structural boosting, metadata filtering,
reranking — whatever that pipeline is configured with), not a reconstructed approximation.

## Layers

| Layer | Path | Responsibility |
|---|---|---|
| Domain entities | `backend/domain/entities/{benchmark_question,retrieval_benchmark_result,retrieval_benchmark_report}.py` | `BenchmarkQuestion`, `RetrievalBenchmarkResult` (per-question), `RetrievalBenchmarkReport` (aggregate) |
| Metrics | `backend/rag/evaluation/metrics.py` | Pure functions: `recall_at_k`, `reciprocal_rank`, `dcg_at_k`, `ndcg_at_k` — no I/O |
| Evaluator | `backend/rag/evaluation/retrieval_evaluator.py` | `RetrievalEvaluator` — depends only on `IQueryProcessor` + `IRagRetrievalPipeline` |
| Benchmark loading | `backend/rag/evaluation/benchmark_loader.py` | `load_benchmark_questions(path) -> list[BenchmarkQuestion]` (JSONL) |
| Report rendering | `backend/rag/evaluation/report_writer.py` | `report_to_json`, `report_to_markdown`, `write_report` |
| Null repository | `backend/rag/evaluation/null_document_repository.py` | `NullDocumentRepository` — no-op `IDocumentRepository` so benchmarking never needs Postgres |
| CLI | `backend/scripts/retrieval_eval/run_benchmark.py` | Wires real Chroma + BM25 + embeddings + `RagRetrievalService`, runs a benchmark, writes a report |
| Sample benchmark | `backend/scripts/retrieval_eval/sample_benchmark.jsonl` | Template — placeholder chunk ids, not real ground truth |

## Benchmark file format (JSONL)

```json
{"question": "What are the essential elements of a State?", "relevant_chunk_ids": ["<uuid-1>"]}
{"question": "What is direct democracy?", "relevant_chunk_ids": ["<uuid-2>"], "relevance_grades": {"<uuid-2>": 2}}
```

`relevance_grades` is optional graded relevance (for nDCG), keyed by chunk id — any id not listed
there defaults to binary relevance (`1` if in `relevant_chunk_ids`, else `0`). Find real chunk ids
with `python scripts/check_chroma_chunks.py --limit 50`.

## Metrics

- **Recall@k** — fraction of ground-truth relevant ids found in the first `k` retrieved ids.
- **MRR** — mean reciprocal rank of the first relevant id found (0 if none).
- **nDCG@k** (default k=10) — DCG@k normalized by the ideal ordering's DCG; supports graded
  relevance.
- **Latency** — wall-clock time of the full `IRagRetrievalPipeline.retrieve()` call per question
  (embed + hybrid retrieval + rerank + citations) — a coarser, benchmark-level number,
  complementary to (not a replacement for) the existing per-component Prometheus metrics
  (`InstrumentedVectorIndex`/`InstrumentedKeywordIndex`/`InstrumentedReranker`).
- **Content-type distribution** / **chunk-source distribution** — histograms of `content_type` /
  `document_id` across every retrieved chunk in the run.

## Usage

```python
from rag.evaluation.benchmark_loader import load_benchmark_questions
from rag.evaluation.retrieval_evaluator import RetrievalEvaluator
from rag.evaluation.report_writer import write_report

questions = load_benchmark_questions(Path("benchmark.jsonl"))
evaluator = RetrievalEvaluator(query_processor=QueryProcessor(), rag_retrieval_pipeline=retrieval_service)
report = await evaluator.evaluate(questions, retrieval_config={"rrf_k": 60, ...})
write_report(report, out_dir=Path("tmp/retrieval_eval/benchmark_reports"), run_id="2026-07-09T...")
```

Or via the CLI, which assembles the real stack (Chroma + BM25 + `build_embedding_service` +
`HybridRetriever` + `BM25Reranker` + `QueryExpander`, no Postgres needed since citations aren't
scored):

```
python scripts/retrieval_eval/run_benchmark.py --benchmark path/to/benchmark.jsonl
```

Every tunable retrieval knob is exposed as a CLI flag (`--rrf-k`, `--candidate-pool-size`,
`--structural-boost-weight`, `--no-query-expansion`, top-k values) so two configurations can be
benchmarked and diffed without a code change; the flags used are recorded in the report's
`retrieval_config` for reproducibility. `--rerank-top-k` defaults higher (10) than production (5)
so Recall@10/nDCG@10 aren't capped by too few reranked results.

## Report

Two files per run, `<run_id>.json` (full detail, including every per-question result) and
`<run_id>.md` (human-readable summary table), written to the output directory rather than
overwritten — reports accumulate so different runs/configurations stay comparable.

## Verified behavior

55 unit tests (hand-computed metric values, benchmark-loader edge cases, evaluator aggregation
with fakes, report-rendering content checks) plus one full end-to-end smoke test using the *real*
`RagRetrievalService`/`HybridRetriever`/`BM25Reranker`/`ChromaVectorIndex`/`BM25Index`/
`QueryExpander` stack (only the embedding call stubbed, to avoid a live OpenAI dependency),
confirming the whole chain produces a correct report and valid JSON/Markdown files.

## Known gaps / next steps

- `sample_benchmark.jsonl` is a template with placeholder chunk ids — not a validated benchmark;
  building a real one requires labeling real chunk ids against real questions.
- No comparison tooling yet (e.g. diffing two report JSONs) — comparing runs today is manual.
- The CLI's own `RagRetrievalService` construction is separate from production DI
  (`api/v1/dependencies/study.py`) — they can drift if one is tuned without the other being
  considered, though both now read the same underlying `Settings` defaults where applicable.
