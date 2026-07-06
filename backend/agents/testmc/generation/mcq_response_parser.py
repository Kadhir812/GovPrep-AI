import json
import logging

from core.exceptions.test_generation import TestGenerationError
from domain.entities.generated_mcq import GeneratedMcq
from domain.entities.scored_chunk import ScoredChunk

_logger = logging.getLogger(__name__)


def chunk_topic(chunk: ScoredChunk) -> str | None:
    """Same section -> heading -> unit fallback used by build_citation_label
    / CitationGenerator, minus the page range - a topic label, not a full
    citation."""
    topic = chunk.metadata.get("section") or chunk.metadata.get("heading") or chunk.metadata.get("unit")
    return str(topic) if topic else None


def parse_mcq_response(
    content: str | None, question_count: int, chunks: list[ScoredChunk], difficulty: str
) -> list[GeneratedMcq]:
    """Shared by every IMcqGenerator implementation (OpenAI, Groq, ...) so a
    malformed response fails the same way - TestGenerationError - regardless
    of which provider produced it."""
    try:
        payload = json.loads(content) if content else {}
        raw_questions = payload["questions"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise TestGenerationError("Model response did not match the expected structured schema") from exc

    questions: list[GeneratedMcq] = []
    for position, raw_question in enumerate(raw_questions):
        # The model isn't asked to self-report which excerpt grounded each
        # question, so the source chunk (and therefore topic) is a
        # best-effort round-robin assignment across the retrieved chunks in
        # order, rather than an exact per-question attribution.
        topic = chunk_topic(chunks[position % len(chunks)])
        mcq = _to_generated_mcq(raw_question, topic, difficulty)
        if mcq is None:
            _logger.warning("Dropping malformed generated question: %r", raw_question)
            continue
        questions.append(mcq)
    return questions[:question_count]


def _to_generated_mcq(raw_question: object, topic: str | None, difficulty: str) -> GeneratedMcq | None:
    if not isinstance(raw_question, dict):
        return None

    question_text = raw_question.get("question_text")
    options = raw_question.get("options")
    correct_answer = raw_question.get("correct_answer")

    if not question_text or not isinstance(options, list) or len(options) < 2 or not correct_answer:
        return None

    options_tuple = tuple(str(option) for option in options)
    if correct_answer not in options_tuple:
        return None

    return GeneratedMcq(
        question_text=str(question_text),
        options=options_tuple,
        correct_answer=str(correct_answer),
        topic=topic,
        difficulty=difficulty,
    )
