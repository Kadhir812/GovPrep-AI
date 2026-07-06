from domain.entities.built_prompt import BuiltPrompt
from domain.entities.generated_answer import GeneratedAnswer
from domain.interfaces.answer_generator import IAnswerGenerator


class StudyAnswerGenerator:
    """Study Agent's answer-generation step: takes an already-built Study
    Agent prompt (see agents/study/prompting/study_prompt_builder.py) and
    calls an LLM to produce the final answer - explaining, comparing, giving
    examples, or summarizing, per whichever intent-specific instructions are
    already baked into the prompt's system_prompt.

    Delegates entirely to IAnswerGenerator (OpenAIAnswerGenerator in
    practice, see rag/generation/) rather than reimplementing the model
    call, retry behavior, or structured-output parsing. The caller is
    responsible for constructing that IAnswerGenerator with
    no_context_answer=agents.study.prompting.templates.INSUFFICIENT_EVIDENCE_NOTICE
    so the deterministic no-context short-circuit matches the Study Agent's
    own wording rather than the general RAG pipeline's.

    "Always cite sources" / "never answer outside retrieved context" are
    enforced upstream (the prompt's grounding instructions plus the
    underlying generator's structured `sufficient_evidence`/`citations_used`
    output) - this class adds no extra validation of its own, matching how
    rag/generation/openai_answer_generator.py already treats that as a
    model judgment call, not something re-checked here."""

    def __init__(self, answer_generator: IAnswerGenerator) -> None:
        self._answer_generator = answer_generator

    def generate(self, prompt: BuiltPrompt) -> GeneratedAnswer:
        return self._answer_generator.generate(prompt)
