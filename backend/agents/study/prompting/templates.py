from domain.entities.intent import Intent

# The Study Agent's own insufficient-evidence wording. Deliberately distinct
# from rag/prompting/prompt_templates.py's NO_CONTEXT_NOTICE, which is a
# display string substituted into the context block - this is the literal
# text the model is instructed to output as its entire answer when the
# retrieved context can't support one.
INSUFFICIENT_EVIDENCE_NOTICE = "I couldn't find enough evidence."

# Placeholder shown in the context block itself when no chunks were
# retrieved. Separate from INSUFFICIENT_EVIDENCE_NOTICE: this is what the
# model reads as "context"; INSUFFICIENT_EVIDENCE_NOTICE is what it must
# write back as the answer.
NO_CONTEXT_PLACEHOLDER = "No context was retrieved for this question."

# Grounding rules applied regardless of intent - always ground in retrieved
# context, never invent facts, use the exact insufficient-evidence wording
# above, and cite every claim. Layered under the intent-specific instruction
# below rather than replaced by it.
GROUNDING_INSTRUCTIONS = (
    "You are a study assistant. Always base your answer strictly on the retrieved context "
    "provided below - never invent facts, figures, names, or details that are not present in "
    "that context, even if you believe you know the answer from general knowledge.\n"
    f'If the retrieved context is insufficient to answer the question, respond with exactly '
    f'this text and nothing else: "{INSUFFICIENT_EVIDENCE_NOTICE}"\n'
    "Otherwise, cite every claim using the excerpt's citation marker (e.g. [1] or [2]) right "
    "after the sentence it supports."
)

# Per-intent instructions, swappable via
# StudyPromptBuilder(intent_instructions=...) without touching
# StudyPromptBuilder itself - same pluggable-default pattern as
# DEFAULT_SYSTEM_INSTRUCTIONS in rag/prompting/prompt_templates.py.
INTENT_INSTRUCTIONS: dict[Intent, str] = {
    Intent.EXPLAIN: (
        "Explain the concept the question asks about clearly and in your own words, using only "
        "the context above, citing sources with their citation markers (e.g. [1])."
    ),
    Intent.COMPARE: (
        "Compare the relevant items from the context above point by point, highlighting their "
        "similarities and differences, citing sources with their citation markers (e.g. [1])."
    ),
    Intent.EXAMPLE: (
        "Give one or more concrete examples drawn from the context above that illustrate the "
        "question, citing sources with their citation markers (e.g. [1])."
    ),
    Intent.SUMMARIZE: (
        "Summarize the key points from the context above concisely, without adding new "
        "information, citing sources with their citation markers (e.g. [1])."
    ),
}
