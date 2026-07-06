import logging

from groq import APIConnectionError, APITimeoutError, Groq, InternalServerError, RateLimitError

from core.exceptions.answer_generation import AnswerGenerationError
from domain.entities.built_prompt import BuiltPrompt
from domain.entities.generated_answer import GeneratedAnswer
from domain.interfaces.answer_generator import IAnswerGenerator
from rag.embeddings.retry import retry_with_backoff
from rag.generation.structured_answer_parser import parse_structured_answer

_RETRYABLE_ERRORS = (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError)

_logger = logging.getLogger(__name__)

_NO_CONTEXT_ANSWER = "I don't have enough information in the retrieved material to answer this question."

_STRUCTURED_OUTPUT_INSTRUCTION = (
    "\n\nRespond with ONLY a JSON object with exactly these keys: "
    '"answer" (string), "sufficient_evidence" (boolean, true only if the '
    'context had enough information to answer), "citations_used" (array of '
    'citation marker strings exactly as they appear in the context, e.g. '
    '["[1]"]). No other text, no markdown code fences.'
)


class GroqAnswerGenerator(IAnswerGenerator):
    """Same contract as OpenAIAnswerGenerator, backed by Groq's chat
    completions API. Groq only supports JSON *mode*
    (response_format={"type": "json_object"}), not OpenAI's stricter
    json_schema structured outputs, so the required shape is enforced by
    prompt instruction instead and parsed by the same shared parser
    (structured_answer_parser) - a malformed response fails the same way
    (AnswerGenerationError) regardless of which provider produced it."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "llama-3.3-70b-versatile",
        temperature: float = 0.0,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 1.0,
        request_timeout: float = 60.0,
        client: Groq | None = None,
        no_context_answer: str = _NO_CONTEXT_ANSWER,
    ) -> None:
        self._client = client or Groq(api_key=api_key, max_retries=0, timeout=request_timeout)
        self._model = model
        self._temperature = temperature
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._no_context_answer = no_context_answer

    def generate(self, prompt: BuiltPrompt) -> GeneratedAnswer:
        if not prompt.citations:
            return GeneratedAnswer(
                answer=self._no_context_answer, sufficient_evidence=False, citations=(), model=self._model
            )

        try:
            response = retry_with_backoff(
                lambda: self._client.chat.completions.create(
                    model=self._model,
                    temperature=self._temperature,
                    messages=[
                        {
                            "role": "system",
                            "content": prompt.system_prompt + _STRUCTURED_OUTPUT_INSTRUCTION,
                        },
                        {"role": "user", "content": prompt.user_prompt},
                    ],
                    response_format={"type": "json_object"},
                ),
                retryable_exceptions=_RETRYABLE_ERRORS,
                max_retries=self._max_retries,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except _RETRYABLE_ERRORS as exc:
            raise AnswerGenerationError(f"Answer generation failed after {self._max_retries} retries") from exc

        return parse_structured_answer(response.choices[0].message.content, prompt, self._model)
