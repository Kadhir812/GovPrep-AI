from agents.study.prompting.templates import (
    GROUNDING_INSTRUCTIONS,
    INSUFFICIENT_EVIDENCE_NOTICE,
    INTENT_INSTRUCTIONS,
    NO_CONTEXT_PLACEHOLDER,
)
from domain.entities.intent import Intent


class TestGroundingInstructionsCoverEveryRequirement:
    """Locks in each of the six answer-generation requirements as an actual
    directive in the prompt text sent to the model - these are the only
    lever this codebase has over LLM behavior, so the regression coverage is
    "the instruction is still there," not runtime behavior of the model
    itself."""

    def test_prefers_textbook_wording_over_paraphrasing(self):
        assert "textbook's own wording" in GROUNDING_INSTRUCTIONS

    def test_instructs_against_over_summarizing(self):
        assert "over-summarize" in GROUNDING_INSTRUCTIONS

    def test_instructs_to_preserve_definitions(self):
        assert "definitions" in GROUNDING_INSTRUCTIONS
        assert "definition" in GROUNDING_INSTRUCTIONS

    def test_instructs_to_combine_chunks_only_when_necessary(self):
        assert "only combine information from multiple chunks" in GROUNDING_INSTRUCTIONS

    def test_instructs_never_to_answer_outside_context(self):
        assert "never invent facts, figures, names, or details" in GROUNDING_INSTRUCTIONS
        assert "strictly on the retrieved context" in GROUNDING_INSTRUCTIONS

    def test_instructs_to_state_insufficient_evidence_explicitly(self):
        assert INSUFFICIENT_EVIDENCE_NOTICE in GROUNDING_INSTRUCTIONS
        assert "insufficient" in GROUNDING_INSTRUCTIONS

    def test_mentions_exam_preparation_context(self):
        assert "exam" in GROUNDING_INSTRUCTIONS.lower()


class TestInsufficientEvidenceWordingUnchanged:
    """This exact string is a load-bearing contract elsewhere (the model is
    told to output it verbatim, and OpenAIAnswerGenerator/StudyAnswerGenerator
    are wired with it as `no_context_answer`) - it must not have been
    altered by this change."""

    def test_notice_text_unchanged(self):
        assert INSUFFICIENT_EVIDENCE_NOTICE == "I couldn't find enough evidence."

    def test_no_context_placeholder_unchanged(self):
        assert NO_CONTEXT_PLACEHOLDER == "No context was retrieved for this question."


class TestIntentInstructionsAlignWithGrounding:
    def test_every_intent_has_an_instruction(self):
        """INTENT_INSTRUCTIONS must cover the entire Intent enum - the
        original four plus the four study modes added in Phase 2 Module 1
        (Simplify/Key Points/Short Notes/Revision Notes). A new Intent
        member with no matching entry here would KeyError at prompt-build
        time, not fail loudly at import time - this is the regression
        guard for that."""
        assert set(INTENT_INSTRUCTIONS.keys()) == set(Intent)

    def test_explain_no_longer_asks_for_the_students_own_words(self):
        """"In your own words" directly conflicted with "prefer the
        textbook's own wording" - this must be gone."""
        assert "own words" not in INTENT_INSTRUCTIONS[Intent.EXPLAIN]

    def test_explain_stays_close_to_textbook_wording(self):
        assert "textbook's own wording" in INTENT_INSTRUCTIONS[Intent.EXPLAIN]

    def test_summarize_does_not_permit_dropping_definitions(self):
        assert "without omitting a definition" in INTENT_INSTRUCTIONS[Intent.SUMMARIZE]

    def test_summarize_still_forbids_new_information(self):
        assert "without adding new information" in INTENT_INSTRUCTIONS[Intent.SUMMARIZE]

    def test_every_intent_still_requires_citation_markers(self):
        for intent, instruction in INTENT_INSTRUCTIONS.items():
            assert "citation markers" in instruction, f"{intent} lost its citation requirement"


class TestStudyModeInstructionsAreDistinct:
    """Phase 2 Module 1: each study mode's instruction must actually shape
    the response differently, not just be a copy-pasted variant - these
    checks pin the one or two words that make each mode's output
    recognizably different from the others (bulleted vs prose, simplified
    vs textbook wording, exam-structured vs conversational)."""

    def test_simplify_asks_for_simpler_language_but_keeps_the_technical_term(self):
        instruction = INTENT_INSTRUCTIONS[Intent.SIMPLIFY]
        assert "simpler" in instruction.lower()
        assert "parentheses" in instruction  # keeps the textbook term recoverable

    def test_key_points_asks_for_a_bulleted_list(self):
        assert "bulleted list" in INTENT_INSTRUCTIONS[Intent.KEY_POINTS]

    def test_short_notes_asks_for_brief_exam_ready_points(self):
        instruction = INTENT_INSTRUCTIONS[Intent.SHORT_NOTES]
        assert "short" in instruction.lower()
        assert "exam-ready" in instruction

    def test_revision_notes_asks_for_headings_or_numbered_points(self):
        instruction = INTENT_INSTRUCTIONS[Intent.REVISION_NOTES]
        assert "headings" in instruction or "numbered points" in instruction

    def test_every_study_mode_still_forbids_dropping_specific_facts(self):
        """The one invariant every mode shares regardless of output shape -
        brevity/simplification is never permission to lose a fact."""
        for intent in (Intent.SIMPLIFY, Intent.KEY_POINTS, Intent.SHORT_NOTES, Intent.REVISION_NOTES):
            instruction = INTENT_INSTRUCTIONS[intent]
            assert "fact" in instruction.lower() or "detail" in instruction.lower(), intent
