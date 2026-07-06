import logging

from groq import APIConnectionError, APITimeoutError, Groq, InternalServerError, RateLimitError

from agents.testmc.generation.mcq_response_parser import parse_mcq_response
from agents.testmc.generation.mcq_templates import MCQ_SYSTEM_INSTRUCTIONS
from core.exceptions.test_generation import TestGenerationError
from domain.entities.generated_mcq import GeneratedMcq
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.mcq_generator import IMcqGenerator
from rag.embeddings.retry import retry_with_backoff

_RETRYABLE_ERRORS = (RateLimitError, APIConnectionError, APITimeoutError, InternalServerError)

_logger = logging.getLogger(__name__)

_STRUCTURED_OUTPUT_INSTRUCTION = (
    "\n\nRespond with ONLY a JSON object with exactly this shape: "
    '{"questions": [{"question_text": string, "options": array of exactly '
    '4 strings, "correct_answer": string matching one option exactly}, ...]}. '
    "No other text, no markdown code fences."
)


class GroqMcqGenerator(IMcqGenerator):
    """Same contract as OpenAIMcqGenerator, backed by Groq's chat
    completions API. Groq only supports JSON *mode*
    (response_format={"type": "json_object"}), not OpenAI's stricter
    json_schema structured outputs, so the required shape is enforced by
    prompt instruction instead and parsed by the same shared parser
    (mcq_response_parser) - a malformed response fails the same way
    (TestGenerationError) regardless of which provider produced it."""

    def __init__(
        self,
        api_key: str | None = None,
        model: str = "llama-3.3-70b-versatile",
        temperature: float = 0.3,
        max_retries: int = 3,
        retry_base_delay_seconds: float = 1.0,
        request_timeout: float = 60.0,
        client: Groq | None = None,
        system_instructions: str = MCQ_SYSTEM_INSTRUCTIONS,
    ) -> None:
        self._client = client or Groq(api_key=api_key, max_retries=0, timeout=request_timeout)
        self._model = model
        self._temperature = temperature
        self._max_retries = max_retries
        self._retry_base_delay_seconds = retry_base_delay_seconds
        self._system_instructions = system_instructions

    def generate(
        self, chunks: list[ScoredChunk], subject: str, chapter: str, difficulty: str, question_count: int
    ) -> list[GeneratedMcq]:
        if not chunks or question_count <= 0:
            return []

        user_prompt = self._build_user_prompt(chunks, subject, chapter, difficulty, question_count)

        try:
            response = retry_with_backoff(
                lambda: self._client.chat.completions.create(
                    model=self._model,
                    temperature=self._temperature,
                    messages=[
                        {
                            "role": "system",
                            "content": self._system_instructions + _STRUCTURED_OUTPUT_INSTRUCTION,
                        },
                        {"role": "user", "content": user_prompt},
                    ],
                    response_format={"type": "json_object"},
                ),
                retryable_exceptions=_RETRYABLE_ERRORS,
                max_retries=self._max_retries,
                base_delay_seconds=self._retry_base_delay_seconds,
            )
        except _RETRYABLE_ERRORS as exc:
            raise TestGenerationError(f"MCQ generation failed after {self._max_retries} retries") from exc

        return parse_mcq_response(response.choices[0].message.content, question_count, chunks, difficulty)

    @staticmethod
    def _build_user_prompt(
        chunks: list[ScoredChunk], subject: str, chapter: str, difficulty: str, question_count: int
    ) -> str:
        context_block = "\n\n".join(f"[{index}] {chunk.text.strip()}" for index, chunk in enumerate(chunks, start=1))
        return (
            f"Subject: {subject}\n"
            f"Chapter: {chapter}\n"
            f"Difficulty: {difficulty}\n"
            f"Generate exactly {question_count} multiple-choice questions.\n\n"
            f"Context:\n{context_block}"
        )
