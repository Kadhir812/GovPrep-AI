import logging

from core.exceptions.answer_generation import AnswerGenerationError
from domain.entities.built_prompt import BuiltPrompt
from domain.entities.generated_answer import GeneratedAnswer
from domain.interfaces.answer_generator import IAnswerGenerator

_logger = logging.getLogger(__name__)


class FallbackAnswerGenerator(IAnswerGenerator):
    """Tries `primary` first; only on AnswerGenerationError does it retry the
    same prompt against `fallback`. Both failing raises one
    AnswerGenerationError carrying both messages - callers see a single,
    honest failure rather than a silently degraded answer."""

    def __init__(self, primary: IAnswerGenerator, fallback: IAnswerGenerator) -> None:
        self._primary = primary
        self._fallback = fallback

    def generate(self, prompt: BuiltPrompt) -> GeneratedAnswer:
        try:
            return self._primary.generate(prompt)
        except AnswerGenerationError as primary_error:
            _logger.warning("Primary answer generator failed, falling back: %s", primary_error)
            try:
                return self._fallback.generate(prompt)
            except AnswerGenerationError as fallback_error:
                raise AnswerGenerationError(
                    f"Primary and fallback answer generation both failed "
                    f"(primary: {primary_error}; fallback: {fallback_error})"
                ) from fallback_error
