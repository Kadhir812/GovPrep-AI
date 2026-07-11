from agents.study.prompting.templates import GROUNDING_INSTRUCTIONS, INTENT_INSTRUCTIONS, NO_CONTEXT_PLACEHOLDER
from domain.entities.built_prompt import BuiltPrompt
from domain.entities.citation import Citation
from domain.entities.intent import Intent
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.study_prompt_builder import IStudyPromptBuilder
from rag.prompting.citation_formatter import build_citation_label


class StudyPromptBuilder(IStudyPromptBuilder):
    """Builds a structured (system_prompt, user_prompt, citations) prompt for
    the Study Agent, tailored to the detected intent - Explain/Compare/
    Example/Summarize plus the study-mode intents Simplify/Key Points/Short
    Notes/Revision Notes (see agents/study/intent/, docs/study-modes.md).
    Adding a new intent never changes this class - INTENT_INSTRUCTIONS is a
    plain dict lookup keyed by Intent, so a new enum member only needs a new
    entry there. Makes no LLM call - same scope as
    rag/prompting/prompt_builder.py's PromptBuilder, this only assembles
    text; a later, not-yet-built Study Agent step is responsible for
    actually calling a model with the result."""

    def __init__(self, intent_instructions: dict[Intent, str] | None = None) -> None:
        self._intent_instructions = intent_instructions if intent_instructions is not None else INTENT_INSTRUCTIONS

    def build(self, user_query: str, intent: Intent, chunks: list[ScoredChunk]) -> BuiltPrompt:
        citations = tuple(
            Citation(marker=f"[{index}]", chunk_id=chunk.chunk_id, label=build_citation_label(chunk.metadata))
            for index, chunk in enumerate(chunks, start=1)
        )

        system_prompt = f"{GROUNDING_INSTRUCTIONS}\n{self._intent_instructions[intent]}"
        context_block = self._build_context_block(chunks, citations)
        user_prompt = f"Question: {user_query.strip()}\n\nContext:\n{context_block}"

        return BuiltPrompt(system_prompt=system_prompt, user_prompt=user_prompt, citations=citations)

    @staticmethod
    def _build_context_block(chunks: list[ScoredChunk], citations: tuple[Citation, ...]) -> str:
        if not chunks:
            return NO_CONTEXT_PLACEHOLDER
        sections = [
            f"{citation.marker} ({citation.label})\n{chunk.text.strip()}"
            for chunk, citation in zip(chunks, citations)
        ]
        return "\n\n".join(sections)
