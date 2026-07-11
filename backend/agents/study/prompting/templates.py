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
#
# Tuned for TNPSC-style exam preparation: an exam answer needs the
# textbook's own precise wording and definitions, not a fluent but vague
# paraphrase - so this instructs the model toward textbook fidelity and
# against over-summarizing, on top of the pre-existing grounding/citation/
# insufficient-evidence rules.
GROUNDING_INSTRUCTIONS = (
    "You are a study assistant helping a student prepare for a competitive exam (TNPSC-style). "
    "Always base your answer strictly on the retrieved context provided below - never invent "
    "facts, figures, names, or details that are not present in that context, even if you believe "
    "you know the answer from general knowledge.\n"
    "Prefer the textbook's own wording for key facts, terms, and definitions over paraphrasing "
    "them in your own words; only rephrase when the context's own wording is unclear or "
    "incomplete.\n"
    "Preserve important definitions as given in the context rather than compressing them into a "
    "vague one-line summary - a definition the exam could ask for should stay recognizable in "
    "your answer.\n"
    "Being concise is fine, but never at the cost of dropping a specific fact, name, number, or "
    "definition the context actually provides - do not over-summarize into a vague "
    "generalization.\n"
    "Rely on a single chunk of context when it already answers the question fully; only combine "
    "information from multiple chunks when the question genuinely requires it.\n"
    "If the question asks you to pair, match, or connect two things (e.g. a right with its "
    "corresponding duty), only state a specific pairing if the context itself draws that "
    "connection - do not invent a plausible-sounding pairing the context never actually makes.\n"
    f'If the retrieved context is insufficient to answer the question, respond with exactly '
    f'this text and nothing else: "{INSUFFICIENT_EVIDENCE_NOTICE}"\n'
    "Otherwise, cite every claim using the excerpt's citation marker (e.g. [1] or [2]) right "
    "after the sentence it supports."
)

# Per-intent instructions, swappable via
# StudyPromptBuilder(intent_instructions=...) without touching
# StudyPromptBuilder itself - same pluggable-default pattern as
# DEFAULT_SYSTEM_INSTRUCTIONS in rag/prompting/prompt_templates.py.
#
# Study modes (Phase 2 Module 1, docs/study-modes.md): SIMPLIFY/KEY_POINTS/
# SHORT_NOTES/REVISION_NOTES below are response-style instructions only -
# they change how the answer is phrased/shaped, never what it's grounded in.
# Every one of them is layered under the same GROUNDING_INSTRUCTIONS as the
# original four intents, so citations, the insufficient-evidence refusal,
# and textbook-fidelity all apply identically regardless of which mode wins.
INTENT_INSTRUCTIONS: dict[Intent, str] = {
    Intent.EXPLAIN: (
        "Explain the concept the question asks about clearly, staying close to the textbook's own "
        "wording for key terms and definitions rather than paraphrasing them away, using only the "
        "context above, citing sources with their citation markers (e.g. [1])."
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
        "Summarize the key points from the context above concisely, in the textbook's own key "
        "terms, without adding new information and without omitting a definition the context "
        "explicitly gives, citing sources with their citation markers (e.g. [1])."
    ),
    Intent.SIMPLIFY: (
        "Explain the concept the question asks about in simpler, more accessible language than the "
        "textbook's own wording - break down difficult terms and long sentences into shorter, "
        "everyday phrasing a beginner could follow - but every fact, name, number, and definition "
        "you state must still come directly from the context above; simplifying the language is not "
        "permission to soften, generalize, or drop a specific detail the context actually gives. "
        "When you simplify a technical term, keep the textbook's own term in parentheses right "
        "after your simpler phrasing so the student can still recognize it in an exam, using only "
        "the context above, citing sources with their citation markers (e.g. [1])."
    ),
    Intent.KEY_POINTS: (
        "Extract the key points from the context above as a short bulleted list, one point per "
        "line, in the textbook's own key terms - each bullet should be a single self-contained "
        "fact, definition, or feature, not a paraphrased summary sentence. Do not omit a specific "
        "fact, name, number, or definition the context provides just to keep the list short, using "
        "only the context above, citing sources with their citation markers (e.g. [1]) at the end "
        "of each bullet."
    ),
    Intent.SHORT_NOTES: (
        "Write short, exam-ready notes on the topic from the context above: brief bulleted or "
        "numbered points a student could revise from quickly, using the textbook's own terms for "
        "definitions and key facts rather than paraphrasing them away. Keep each point short, but "
        "never at the cost of dropping a specific fact, name, number, or definition the context "
        "actually provides, using only the context above, citing sources with their citation "
        "markers (e.g. [1])."
    ),
    Intent.REVISION_NOTES: (
        "Write concise revision notes on the topic from the context above, organized under short "
        "headings or numbered points, structured for a student revising just before an exam - "
        "prioritize definitions, key terms, names, dates, articles/sections, and any classification "
        "or list structure the textbook itself uses, in the textbook's own wording. Do not add "
        "explanatory prose beyond what helps recall; do not omit a specific fact, name, number, or "
        "definition the context actually provides, using only the context above, citing sources "
        "with their citation markers (e.g. [1])."
    ),
}
