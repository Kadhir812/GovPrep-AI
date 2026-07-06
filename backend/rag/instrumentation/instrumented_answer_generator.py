import time

from core.rag_metrics import rag_grounding_failures_total, rag_llm_latency_seconds
from domain.entities.built_prompt import BuiltPrompt
from domain.entities.generated_answer import GeneratedAnswer
from domain.interfaces.answer_generator import IAnswerGenerator


class InstrumentedAnswerGenerator(IAnswerGenerator):
    """Prometheus decorator around an IAnswerGenerator: times generate() into
    rag_llm_latency_seconds and increments rag_grounding_failures_total
    whenever the generator reports insufficient evidence, without altering
    the wrapped generator's behavior."""

    def __init__(self, inner: IAnswerGenerator) -> None:
        self._inner = inner

    def generate(self, prompt: BuiltPrompt) -> GeneratedAnswer:
        start_time = time.perf_counter()
        try:
            generated = self._inner.generate(prompt)
        finally:
            rag_llm_latency_seconds.observe(time.perf_counter() - start_time)

        if not generated.sufficient_evidence:
            rag_grounding_failures_total.inc()

        return generated
