import uuid
from collections import defaultdict

from core.exceptions.test_attempt import TestAttemptNotFoundError, TestAttemptNotScoredError
from domain.entities.analytics_result import AnalyticsResult
from domain.entities.difficulty_breakdown import DifficultyBreakdown
from domain.interfaces.answer_repository import IAnswerRepository
from domain.interfaces.question_repository import IQuestionRepository
from domain.interfaces.score_repository import IScoreRepository
from domain.interfaces.test_attempt_repository import ITestAttemptRepository

# A topic is "weak" below this accuracy and "strong" at or above the second
# threshold - the band in between (an unremarkable middle) is reported in
# neither list rather than being forced into one, matching how this
# codebase prefers reporting the truth of what's knowable over a fabricated
# finer-grained signal (see docs/knowledge-base-api.md's progress_percent).
WEAK_TOPIC_THRESHOLD = 50.0
STRONG_TOPIC_THRESHOLD = 80.0

_UNSPECIFIED_TOPIC = "Unspecified"
_UNSPECIFIED_DIFFICULTY = "unspecified"


class AnalyticsService:
    """Read-only analytics for one already-graded test attempt: reads back
    what EvaluationService already stored (score, per-question answers) and
    the test's own questions (topic/difficulty, tagged at generation time by
    TestGeneratorService/OpenAIMcqGenerator), and buckets performance by
    topic and difficulty. No charts, no frontend - a plain data result. No
    history or cross-attempt trends either - only this one attempt_id."""

    def __init__(
        self,
        test_attempt_repository: ITestAttemptRepository,
        score_repository: IScoreRepository,
        answer_repository: IAnswerRepository,
        question_repository: IQuestionRepository,
    ) -> None:
        self._test_attempt_repository = test_attempt_repository
        self._score_repository = score_repository
        self._answer_repository = answer_repository
        self._question_repository = question_repository

    async def get_analytics(self, attempt_id: uuid.UUID) -> AnalyticsResult:
        test_attempt = await self._test_attempt_repository.get_by_id(attempt_id)
        if test_attempt is None:
            raise TestAttemptNotFoundError(f"Test attempt {attempt_id} not found")

        score = await self._score_repository.get_by_test_attempt_id(attempt_id)
        if score is None:
            raise TestAttemptNotScoredError(f"Test attempt {attempt_id} has not been scored yet")

        answers = await self._answer_repository.get_by_test_attempt_id(attempt_id)
        questions_by_id = {
            question.id: question for question in await self._question_repository.get_by_test_id(test_attempt.test_id)
        }

        topic_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])  # topic -> [correct, total]
        difficulty_totals: dict[str, list[int]] = defaultdict(lambda: [0, 0])

        for answer in answers:
            question = questions_by_id.get(answer.question_id)
            topic = (question.topic if question else None) or _UNSPECIFIED_TOPIC
            difficulty = (question.difficulty if question else None) or _UNSPECIFIED_DIFFICULTY

            for totals, key in ((topic_totals, topic), (difficulty_totals, difficulty)):
                totals[key][1] += 1
                if answer.is_correct:
                    totals[key][0] += 1

        weak_topics = tuple(
            topic for topic, (correct, total) in topic_totals.items() if _accuracy(correct, total) < WEAK_TOPIC_THRESHOLD
        )
        strong_topics = tuple(
            topic
            for topic, (correct, total) in topic_totals.items()
            if _accuracy(correct, total) >= STRONG_TOPIC_THRESHOLD
        )
        difficulty_breakdown = tuple(
            DifficultyBreakdown(difficulty=difficulty, total=total, correct=correct, accuracy=_accuracy(correct, total))
            for difficulty, (correct, total) in difficulty_totals.items()
        )

        return AnalyticsResult(
            score=score.correct_answers,
            accuracy=score.score_percent,
            weak_topics=weak_topics,
            strong_topics=strong_topics,
            difficulty_breakdown=difficulty_breakdown,
        )


def _accuracy(correct: int, total: int) -> float:
    return round((correct / total) * 100, 2) if total else 0.0
