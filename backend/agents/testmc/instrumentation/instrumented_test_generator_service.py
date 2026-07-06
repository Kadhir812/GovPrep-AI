import time

from agents.testmc.generation.test_generator_service import TestGeneratorService
from core.test_metrics import (
    difficulty_breakdown,
    mcqs_generated_total,
    test_generation_latency_seconds,
    tests_generated_total,
)
from domain.entities.generated_test import GeneratedTest


class InstrumentedTestGeneratorService:
    """Prometheus decorator around a TestGeneratorService: times generate()
    into test_generation_latency_seconds and, on success, increments
    tests_generated_total, mcqs_generated_total (by question count), and
    difficulty_breakdown (labeled by the requested difficulty), without
    altering the wrapped service's behavior. Any exception is re-raised
    unchanged after latency is recorded."""

    def __init__(self, inner: TestGeneratorService) -> None:
        self._inner = inner

    async def generate(self, chapter: str, subject: str, difficulty: str, question_count: int) -> GeneratedTest:
        start_time = time.perf_counter()
        try:
            generated_test = await self._inner.generate(
                chapter=chapter, subject=subject, difficulty=difficulty, question_count=question_count
            )
        finally:
            test_generation_latency_seconds.observe(time.perf_counter() - start_time)

        tests_generated_total.inc()
        mcqs_generated_total.inc(len(generated_test.questions))
        difficulty_breakdown.labels(difficulty=difficulty).inc()

        return generated_test
