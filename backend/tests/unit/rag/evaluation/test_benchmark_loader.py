import pytest

from rag.evaluation.benchmark_loader import load_benchmark_questions


def _write(tmp_path, content: str):
    path = tmp_path / "benchmark.jsonl"
    path.write_text(content, encoding="utf-8")
    return path


def test_loads_basic_questions(tmp_path):
    path = _write(
        tmp_path,
        '{"question": "What is a State?", "relevant_chunk_ids": ["c1", "c2"]}\n'
        '{"question": "What is Democracy?", "relevant_chunk_ids": ["c3"]}\n',
    )

    questions = load_benchmark_questions(path)

    assert len(questions) == 2
    assert questions[0].question == "What is a State?"
    assert questions[0].relevant_chunk_ids == ("c1", "c2")
    assert questions[1].relevant_chunk_ids == ("c3",)


def test_relevance_grades_are_optional_and_default_empty(tmp_path):
    path = _write(tmp_path, '{"question": "q", "relevant_chunk_ids": ["c1"]}\n')

    [question] = load_benchmark_questions(path)

    assert question.relevance_grades == {}


def test_relevance_grades_are_parsed_when_present(tmp_path):
    path = _write(tmp_path, '{"question": "q", "relevant_chunk_ids": ["c1"], "relevance_grades": {"c1": 2}}\n')

    [question] = load_benchmark_questions(path)

    assert question.relevance_grades == {"c1": 2}


def test_blank_lines_are_skipped(tmp_path):
    path = _write(tmp_path, '{"question": "q1", "relevant_chunk_ids": ["c1"]}\n\n\n{"question": "q2", "relevant_chunk_ids": ["c2"]}\n')

    questions = load_benchmark_questions(path)

    assert len(questions) == 2


def test_missing_question_field_raises(tmp_path):
    path = _write(tmp_path, '{"relevant_chunk_ids": ["c1"]}\n')

    with pytest.raises(ValueError, match="missing required"):
        load_benchmark_questions(path)


def test_missing_relevant_chunk_ids_field_raises(tmp_path):
    path = _write(tmp_path, '{"question": "q"}\n')

    with pytest.raises(ValueError, match="missing required"):
        load_benchmark_questions(path)


def test_empty_file_returns_empty_list(tmp_path):
    path = _write(tmp_path, "")

    assert load_benchmark_questions(path) == []
