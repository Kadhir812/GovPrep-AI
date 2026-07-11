from domain.entities.benchmark_question import BenchmarkQuestion


def test_relevance_for_defaults_to_binary_relevance():
    question = BenchmarkQuestion(question="q", relevant_chunk_ids=("a", "b"))

    assert question.relevance_for("a") == 1
    assert question.relevance_for("b") == 1
    assert question.relevance_for("z") == 0


def test_relevance_grades_override_the_binary_default():
    question = BenchmarkQuestion(question="q", relevant_chunk_ids=("a", "b"), relevance_grades={"a": 3})

    assert question.relevance_for("a") == 3
    assert question.relevance_for("b") == 1  # not overridden, still binary default


def test_relevance_grades_can_apply_to_ids_not_in_relevant_chunk_ids():
    question = BenchmarkQuestion(question="q", relevant_chunk_ids=(), relevance_grades={"z": 2})

    assert question.relevance_for("z") == 2


def test_relevance_by_id_merges_defaults_and_overrides():
    question = BenchmarkQuestion(question="q", relevant_chunk_ids=("a", "b"), relevance_grades={"a": 3})

    assert question.relevance_by_id() == {"a": 3, "b": 1}


def test_no_relevance_grades_defaults_to_empty_dict():
    question = BenchmarkQuestion(question="q", relevant_chunk_ids=("a",))

    assert question.relevance_grades == {}
    assert question.relevance_by_id() == {"a": 1}
