import json
from dataclasses import asdict
from pathlib import Path

from domain.entities.retrieval_benchmark_report import RetrievalBenchmarkReport


def report_to_json(report: RetrievalBenchmarkReport) -> str:
    """Full-detail machine-readable rendering, including every per-question
    result - dict keys are coerced to str so int-keyed fields (recall_at_k)
    round-trip through JSON, which only supports string object keys."""
    payload = asdict(report)
    payload["average_recall_at_k"] = {str(k): v for k, v in report.average_recall_at_k.items()}
    payload["per_question_results"] = [
        {**asdict(result), "recall_at_k": {str(k): v for k, v in result.recall_at_k.items()}}
        for result in report.per_question_results
    ]
    return json.dumps(payload, indent=2, ensure_ascii=False)


def report_to_markdown(report: RetrievalBenchmarkReport) -> str:
    """Human-readable summary - the aggregate numbers a reviewer actually
    wants to scan, plus a per-question table for spotting which specific
    questions regressed."""
    lines: list[str] = []
    lines.append("# Retrieval Benchmark Report")
    lines.append("")
    lines.append(f"Generated: {report.generated_at}")
    lines.append(f"Questions evaluated: {report.question_count}")
    lines.append("")

    if report.retrieval_config:
        lines.append("## Retrieval configuration")
        lines.append("")
        for key, value in report.retrieval_config.items():
            lines.append(f"- `{key}`: {value}")
        lines.append("")

    lines.append("## Aggregate metrics")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|---|---:|")
    for k in sorted(report.average_recall_at_k):
        lines.append(f"| Recall@{k} | {report.average_recall_at_k[k]:.4f} |")
    lines.append(f"| MRR | {report.mean_reciprocal_rank:.4f} |")
    lines.append(f"| nDCG | {report.average_ndcg:.4f} |")
    lines.append("")

    lines.append("## Retrieval latency (seconds)")
    lines.append("")
    lines.append("| Stat | Value |")
    lines.append("|---|---:|")
    for stat_name in ("mean", "median", "p95", "min", "max"):
        lines.append(f"| {stat_name} | {report.latency_seconds.get(stat_name, 0.0):.4f} |")
    lines.append("")

    lines.append("## Content-type distribution")
    lines.append("")
    lines.append("| Content type | Count |")
    lines.append("|---|---:|")
    for content_type, count in report.content_type_distribution.items():
        lines.append(f"| {content_type} | {count} |")
    lines.append("")

    lines.append("## Chunk source distribution (by document_id)")
    lines.append("")
    lines.append("| Document | Count |")
    lines.append("|---|---:|")
    for document_id, count in report.chunk_source_distribution.items():
        lines.append(f"| {document_id} | {count} |")
    lines.append("")

    lines.append("## Per-question results")
    lines.append("")
    recall_ks = sorted(report.average_recall_at_k)
    recall_headers = " | ".join(f"Recall@{k}" for k in recall_ks)
    lines.append(f"| Question | {recall_headers} | RR | nDCG | Latency (s) |")
    lines.append("|---" * (4 + len(recall_ks)) + "|")
    for result in report.per_question_results:
        recall_values = " | ".join(f"{result.recall_at_k.get(k, 0.0):.2f}" for k in recall_ks)
        question_display = result.question.replace("|", "\\|")
        lines.append(
            f"| {question_display} | {recall_values} | {result.reciprocal_rank:.2f} | "
            f"{result.ndcg:.2f} | {result.latency_seconds:.3f} |"
        )
    lines.append("")

    return "\n".join(lines)


def write_report(report: RetrievalBenchmarkReport, out_dir: Path, run_id: str) -> dict[str, Path]:
    """Writes both renderings to out_dir/<run_id>.{json,md} and returns their
    paths - called after every benchmark run so results accumulate as
    separate, comparable files rather than overwriting each other."""
    out_dir.mkdir(parents=True, exist_ok=True)
    json_path = out_dir / f"{run_id}.json"
    markdown_path = out_dir / f"{run_id}.md"
    json_path.write_text(report_to_json(report), encoding="utf-8")
    markdown_path.write_text(report_to_markdown(report), encoding="utf-8")
    return {"json": json_path, "markdown": markdown_path}
