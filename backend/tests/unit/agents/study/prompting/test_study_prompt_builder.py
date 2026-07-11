from agents.study.prompting.study_prompt_builder import StudyPromptBuilder
from agents.study.prompting.templates import GROUNDING_INSTRUCTIONS, INTENT_INSTRUCTIONS, NO_CONTEXT_PLACEHOLDER
from domain.entities.intent import Intent
from domain.entities.scored_chunk import ScoredChunk


def _chunk(chunk_id: str, text: str) -> ScoredChunk:
    return ScoredChunk(chunk_id=chunk_id, text=text, metadata={"section": "2.2_essential_elements_of_state"}, score=1.0)


class TestSystemPromptComposition:
    """Regression coverage for the actual wiring - GROUNDING_INSTRUCTIONS
    and the per-intent instruction must both land in system_prompt, in that
    order, for every intent, exactly as before this change."""

    def test_system_prompt_starts_with_grounding_instructions(self):
        prompt = StudyPromptBuilder().build("What is a State?", Intent.EXPLAIN, [_chunk("c1", "text")])

        assert prompt.system_prompt.startswith(GROUNDING_INSTRUCTIONS)

    def test_system_prompt_ends_with_the_matching_intent_instruction(self):
        for intent in Intent:
            prompt = StudyPromptBuilder().build("q", intent, [_chunk("c1", "text")])

            assert prompt.system_prompt == f"{GROUNDING_INSTRUCTIONS}\n{INTENT_INSTRUCTIONS[intent]}"

    def test_new_grounding_directives_reach_the_final_system_prompt(self):
        prompt = StudyPromptBuilder().build("q", Intent.EXPLAIN, [_chunk("c1", "text")])

        assert "textbook's own wording" in prompt.system_prompt
        assert "over-summarize" in prompt.system_prompt
        assert "only combine information from multiple chunks" in prompt.system_prompt

    def test_custom_intent_instructions_still_override_defaults(self):
        """Modularity is preserved: a caller can still swap instructions
        without touching StudyPromptBuilder itself."""
        custom = {intent: "custom instruction" for intent in Intent}
        builder = StudyPromptBuilder(intent_instructions=custom)

        prompt = builder.build("q", Intent.EXPLAIN, [_chunk("c1", "text")])

        assert prompt.system_prompt == f"{GROUNDING_INSTRUCTIONS}\ncustom instruction"


class TestContextBlockUnaffectedByPromptWordingChange:
    """The context block (citations + chunk text) is untouched by this
    change - only the instruction text changed."""

    def test_empty_chunks_still_uses_the_no_context_placeholder(self):
        prompt = StudyPromptBuilder().build("q", Intent.EXPLAIN, [])

        assert NO_CONTEXT_PLACEHOLDER in prompt.user_prompt
        assert prompt.citations == ()

    def test_chunks_still_produce_one_citation_marker_each_in_order(self):
        chunks = [_chunk("c1", "first"), _chunk("c2", "second")]

        prompt = StudyPromptBuilder().build("q", Intent.EXPLAIN, chunks)

        assert [c.marker for c in prompt.citations] == ["[1]", "[2]"]
        assert "[1]" in prompt.user_prompt
        assert "[2]" in prompt.user_prompt
