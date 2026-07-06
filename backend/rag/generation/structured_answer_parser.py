import json
import re

from core.exceptions.answer_generation import AnswerGenerationError
from domain.entities.built_prompt import BuiltPrompt
from domain.entities.citation import Citation
from domain.entities.generated_answer import GeneratedAnswer

_MARKER_DIGITS_PATTERN = re.compile(r"\d+")


def marker_key(marker: str) -> str | None:
    """Extract the digits from a citation marker so "[1]", "1", and " [1] "
    all resolve to the same key. Structured outputs guarantee valid JSON
    shape, not exact string formatting - a model has been observed returning
    the bracket-free form ("1") in citations_used while still writing the
    bracketed form ("[1]") inline in the prose answer, so matching must not
    depend on exact string equality."""
    match = _MARKER_DIGITS_PATTERN.search(marker)
    return match.group(0) if match else None


def parse_structured_answer(content: str | None, prompt: BuiltPrompt, model: str) -> GeneratedAnswer:
    """Shared by every IAnswerGenerator implementation (OpenAI, Groq, ...) so
    a malformed response fails the same way - AnswerGenerationError -
    regardless of which provider produced it."""
    try:
        payload = json.loads(content) if content else {}
        answer = payload["answer"]
        sufficient_evidence = bool(payload["sufficient_evidence"])
        citation_markers = payload["citations_used"]
    except (json.JSONDecodeError, KeyError, TypeError) as exc:
        raise AnswerGenerationError("Model response did not match the expected structured schema") from exc

    citations_by_key = {
        key: citation for citation in prompt.citations if (key := marker_key(citation.marker)) is not None
    }

    used_citations: list[Citation] = []
    seen_keys: set[str] = set()
    for marker in citation_markers:
        key = marker_key(marker)
        if key is None or key not in citations_by_key or key in seen_keys:
            continue
        seen_keys.add(key)
        used_citations.append(citations_by_key[key])

    return GeneratedAnswer(
        answer=answer, sufficient_evidence=sufficient_evidence, citations=tuple(used_citations), model=model
    )
