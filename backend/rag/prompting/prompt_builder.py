from domain.entities.built_prompt import BuiltPrompt
from domain.entities.citation import Citation
from domain.entities.scored_chunk import ScoredChunk
from domain.interfaces.prompt_builder import IPromptBuilder
from rag.prompting.citation_formatter import build_citation_label
from rag.prompting.prompt_templates import ANSWER_INSTRUCTION, DEFAULT_SYSTEM_INSTRUCTIONS, NO_CONTEXT_NOTICE


class PromptBuilder(IPromptBuilder):
    """Builds a structured (system_prompt, user_prompt, citations) prompt from
    a user's question and already-retrieved/reranked chunks. Makes no LLM
    call itself - the result is meant to be handed to a chat-style API
    (system role + user role) by a separate, not-yet-built calling layer."""

    def __init__(self, system_instructions: str = DEFAULT_SYSTEM_INSTRUCTIONS) -> None:
        self._system_instructions = system_instructions

    def build(self, user_query: str, chunks: list[ScoredChunk]) -> BuiltPrompt:
        citations = tuple(
            Citation(marker=f"[{index}]", chunk_id=chunk.chunk_id, label=build_citation_label(chunk.metadata))
            for index, chunk in enumerate(chunks, start=1)
        )
        context_block = self._build_context_block(chunks, citations)

        user_prompt = (
            f"Question: {user_query.strip()}\n\n"
            f"Context:\n{context_block}\n\n"
            f"{ANSWER_INSTRUCTION}"
        )

        return BuiltPrompt(system_prompt=self._system_instructions, user_prompt=user_prompt, citations=citations)

    @staticmethod
    def _build_context_block(chunks: list[ScoredChunk], citations: tuple[Citation, ...]) -> str:
        if not chunks:
            return NO_CONTEXT_NOTICE
        sections = [
            f"{citation.marker} ({citation.label})\n{chunk.text.strip()}"
            for chunk, citation in zip(chunks, citations)
        ]
        return "\n\n".join(sections)
