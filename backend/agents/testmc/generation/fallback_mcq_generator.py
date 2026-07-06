import logging

from core.exceptions.test_generation import TestGenerationError
from domain.entities.generated_mcq import GeneratedMcq
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.mcq_generator import IMcqGenerator

_logger = logging.getLogger(__name__)


class FallbackMcqGenerator(IMcqGenerator):
    """Tries `primary` first; only on TestGenerationError does it retry the
    same request against `fallback`. Both failing raises one
    TestGenerationError carrying both messages - same shape as
    FallbackAnswerGenerator (rag/generation/fallback_answer_generator.py)."""

    def __init__(self, primary: IMcqGenerator, fallback: IMcqGenerator) -> None:
        self._primary = primary
        self._fallback = fallback

    def generate(
        self, chunks: list[ScoredChunk], subject: str, chapter: str, difficulty: str, question_count: int
    ) -> list[GeneratedMcq]:
        try:
            return self._primary.generate(chunks, subject, chapter, difficulty, question_count)
        except TestGenerationError as primary_error:
            _logger.warning("Primary MCQ generator failed, falling back: %s", primary_error)
            try:
                return self._fallback.generate(chunks, subject, chapter, difficulty, question_count)
            except TestGenerationError as fallback_error:
                raise TestGenerationError(
                    f"Primary and fallback MCQ generation both failed "
                    f"(primary: {primary_error}; fallback: {fallback_error})"
                ) from fallback_error
