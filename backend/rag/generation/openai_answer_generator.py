import logging

from openai import APIConnectionError, APITimeoutError, InternalServerError, OpenAI, RateLimitError

from core.exceptions.answer_generation import AnswerGenerationError
from domain.entities.built_prompt import BuiltPrompt
from domain.entities.generated_answer import GeneratedAnswer
from domain.interfaces.answer_generator import IAnswerGenerator
from rag.embeddings.retry import retry_with_backoff
from rag.generation.structured_answer_parser import parse_structured_answer

_RETRYABLE_ERRORS = (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError)

_logger = logging.getLogger(__name__)

_NO_CONTEXT_ANSWER = "I don't have enough information in the retrieved material to answer this question."

_RESPONSE_JSON_SCHEMA = {
    "name": "answer_response",
    "strict": True,
    "schema": {
        "type": "object",
        "properties": {
            "answer": {
                "type": "string",
                "description": "The answer to the user's question, grounded only in the provided context.",
            },
            "sufficient_evidence": {
                "type": "boolean",
                "description": "True only if the provided context contained enough information to answer the question.",
            },
            "citations_used": {
                "type": "array",
                "items": {"type": "string"},
                "description": (
                    "Citation markers from the context that were actually used to answer, exactly "
                    "as they appear in the context (e.g. '[1]', including the brackets)."
                ),
            },
        },
        "required": ["answer", "sufficient_evidence", "citations_used"],
        "additionalProperties": False,
    },
}


class OpenAIAnswerGenerator(IAnswerGenerator):
    """Calls OpenAI's chat completions API with structured outputs
    (response_format=json_schema) so "sufficient evidence" and "which
    citations were used" are reliable structured fields, not something
    guessed by parsing prose. Takes no dependency on retrieval - it only ever
    sees an already-built BuiltPrompt."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "gpt-4o-mini",
        temperature: float = 0.0,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 1.0,
        request_timeout: float = 60.0,
        client: OpenAI | None = None,
        no_context_answer: str = _NO_CONTEXT_ANSWER,
    ) -> None:
        self._client = client or OpenAI(api_key=api_key, max_retries=0, timeout=request_timeout)
        self._model = model
        self._temperature = temperature
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._no_context_answer = no_context_answer

    def generate(self, prompt: BuiltPrompt) -> GeneratedAnswer:
        if not prompt.citations:
            # No retrieved context at all - answer deterministically without
            # spending an API call on an outcome we already know.
            return GeneratedAnswer(
                answer=self._no_context_answer, sufficient_evidence=False, citations=(), model=self._model
            )

        try:
            response = retry_with_backoff(
                lambda: self._client.chat.completions.create(
                    model=self._model,
                    temperature=self._temperature,
                    messages=[
                        {"role": "system", "content": prompt.system_prompt},
                        {"role": "user", "content": prompt.user_prompt},
                    ],
                    response_format={"type": "json_schema", "json_schema": _RESPONSE_JSON_SCHEMA},
                ),
                retryable_exceptions=_RETRYABLE_ERRORS,
                max_retries=self._max_retries,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except _RETRYABLE_ERRORS as exc:
            raise AnswerGenerationError(f"Answer generation failed after {self._max_retries} retries") from exc

        return parse_structured_answer(response.choices[0].message.content, prompt, self._model)
