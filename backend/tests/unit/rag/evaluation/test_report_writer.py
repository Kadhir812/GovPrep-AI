import json
from dataclasses import replace

from domain.entities.retrieval_benchmark_report import RetrievalBenchmarkReport
from domain.entities.retrieval_benchmark_result import RetrievalBenchmarkResult
from rag.evaluation.report_writer import report_to_json, report_to_markdown, write_report


def _sample_report() -> RetrievalBenchmarkReport:
    result = RetrievalBenchmarkResult(
        question="What is a State?",
        retrieved_chunk_ids=("c1", "c2"),
        latency_seconds=0.1234,
        recall_at_k={5: 1.0, 10: 1.0},
        reciprocal_rank=1.0,
        ndcg=1.0,
        content_type_counts={"concept": 2},
        document_id_counts={"book-a": 2},
    )
    return RetrievalBenchmarkReport(
        generated_at="2026-07-09T00:00:00+00:00",
        question_count=1,
        average_recall_at_k={5: 1.0, 10: 1.0},
        mean_reciprocal_rank=1.0,
        average_ndcg=1.0,
        latency_seconds={"mean": 0.1234, "median": 0.1234, "p95": 0.1234, "min": 0.1234, "max": 0.1234},
        content_type_distribution={"concept": 2},
        chunk_source_distribution={"book-a": 2},
        per_question_results=(result,),
        retrieval_config={"rrf_k": 60},
    )


class TestReportToJson:
    def test_round_trips_through_json_parsing(self):
        payload = json.loads(report_to_json(_sample_report()))

        assert payload["question_count"] == 1
        assert payload["mean_reciprocal_rank"] == 1.0
        assert payload["retrieval_config"] == {"rrf_k": 60}

    def test_int_keyed_recall_at_k_becomes_string_keyed(self):
        payload = json.loads(report_to_json(_sample_report()))

        assert payload["average_recall_at_k"] == {"5": 1.0, "10": 1.0}
        assert payload["per_question_results"][0]["recall_at_k"] == {"5": 1.0, "10": 1.0}

    def test_per_question_results_included(self):
        payload = json.loads(report_to_json(_sample_report()))

        assert len(payload["per_question_results"]) == 1
        assert payload["per_question_results"][0]["question"] == "What is a State?"


class TestReportToMarkdown:
    def test_contains_the_expected_section_headers(self):
        markdown = report_to_markdown(_sample_report())

        assert "# Retrieval Benchmark Report" in markdown
        assert "## Aggregate metrics" in markdown
        assert "## Retrieval latency (seconds)" in markdown
        assert "## Content-type distribution" in markdown
        assert "## Chunk source distribution (by document_id)" in markdown
        assert "## Per-question results" in markdown

    def test_contains_recall_rows_for_each_k(self):
        markdown = report_to_markdown(_sample_report())

        assert "Recall@5" in markdown
        assert "Recall@10" in markdown

    def test_contains_the_retrieval_config_when_present(self):
        markdown = report_to_markdown(_sample_report())

        assert "rrf_k" in markdown
        assert "60" in markdown

    def test_omits_config_section_when_empty(self):
        report_without_config = replace(_sample_report(), retrieval_config={})

        markdown = report_to_markdown(report_without_config)

        assert "## Retrieval configuration" not in markdown

    def test_contains_the_question_text_in_the_per_question_table(self):
        markdown = report_to_markdown(_sample_report())

        assert "What is a State?" in markdown

    def test_escapes_pipe_characters_in_question_text(self):
        report = _sample_report()
        weird_result = replace(report.per_question_results[0], question="A | B?")
        report_with_pipe = replace(report, per_question_results=(weird_result,))

        markdown = report_to_markdown(report_with_pipe)

        assert "A \\| B?" in markdown


class TestWriteReport:
    def test_writes_both_json_and_markdown_files(self, tmp_path):
        paths = write_report(_sample_report(), tmp_path, run_id="test-run")

        assert paths["json"].exists()
        assert paths["markdown"].exists()
        assert paths["json"].name == "test-run.json"
        assert paths["markdown"].name == "test-run.md"

    def test_written_json_matches_report_to_json_output(self, tmp_path):
        report = _sample_report()
        paths = write_report(report, tmp_path, run_id="test-run")

        assert paths["json"].read_text(encoding="utf-8") == report_to_json(report)

    def test_creates_output_directory_if_missing(self, tmp_path):
        nested_dir = tmp_path / "does" / "not" / "exist"

        paths = write_report(_sample_report(), nested_dir, run_id="test-run")

        assert paths["json"].exists()
