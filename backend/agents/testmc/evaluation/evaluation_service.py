import uuid

from domain.entities.evaluated_answer import EvaluatedAnswer
from domain.entities.evaluation_result import EvaluationResult
from domain.entities.student_answer import StudentAnswer
from domain.interfaces.answer_repository import IAnswerRepository
from domain.interfaces.question_repository import IQuestionRepository
from domain.interfaces.score_repository import IScoreRepository
from domain.interfaces.test_attempt_repository import ITestAttemptRepository
from domain.interfaces.unit_of_work import IUnitOfWork


class EvaluationService:
    """Grades one test attempt: compares each submitted answer against the
    test's stored correct answer (deterministic text comparison, no LLM),
    calculates the score, and persists a test_attempts row plus one answers
    row per question and one scores row - the tables that
    TestGeneratorService (see agents/testmc/generation/) deliberately never
    touches. Returns only this attempt's own result - no history, no
    trends, no aggregation across attempts."""

    def __init__(
        self,
        question_repository: IQuestionRepository,
        test_attempt_repository: ITestAttemptRepository,
        answer_repository: IAnswerRepository,
        score_repository: IScoreRepository,
        unit_of_work: IUnitOfWork,
    ) -> None:
        self._question_repository = question_repository
        self._test_attempt_repository = test_attempt_repository
        self._answer_repository = answer_repository
        self._score_repository = score_repository
        self._unit_of_work = unit_of_work

    async def evaluate(
        self, test_id: uuid.UUID, user_id: uuid.UUID, student_answers: list[StudentAnswer]
    ) -> EvaluationResult:
        questions = await self._question_repository.get_by_test_id(test_id)
        correct_answers_by_question = {question.id: question.correct_answer for question in questions}

        evaluated_answers = self._compare_answers(student_answers, correct_answers_by_question)
        correct_count = sum(1 for answer in evaluated_answers if answer.is_correct)
        total_questions = len(questions)
        wrong_count = total_questions - correct_count
        percentage = round((correct_count / total_questions) * 100, 2) if total_questions else 0.0

        try:
            test_attempt = await self._test_attempt_repository.create(test_id=test_id, user_id=user_id)
            await self._answer_repository.create_many(test_attempt.id, evaluated_answers)
            await self._test_attempt_repository.mark_completed(test_attempt.id)
            await self._score_repository.create(
                test_attempt_id=test_attempt.id,
                total_questions=total_questions,
                correct_answers=correct_count,
                score_percent=percentage,
            )
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise

        return EvaluationResult(
            attempt_id=test_attempt.id,
            score=correct_count,
            correct=correct_count,
            wrong=wrong_count,
            percentage=percentage,
        )

    @staticmethod
    def _compare_answers(
        student_answers: list[StudentAnswer], correct_answers_by_question: dict[uuid.UUID, str]
    ) -> list[EvaluatedAnswer]:
        """One EvaluatedAnswer per distinct question_id - first occurrence
        wins if a question was answered more than once, since answers has a
        unique (test_attempt_id, question_id) constraint. A question_id not
        belonging to this test (missing from correct_answers_by_question) is
        scored as incorrect rather than raising, since a stray/stale answer
        shouldn't fail the whole evaluation."""
        evaluated: list[EvaluatedAnswer] = []
        seen_question_ids: set[uuid.UUID] = set()
        for student_answer in student_answers:
            if student_answer.question_id in seen_question_ids:
                continue
            seen_question_ids.add(student_answer.question_id)

            correct_answer = correct_answers_by_question.get(student_answer.question_id)
            is_correct = correct_answer is not None and _normalize(student_answer.answer_text) == _normalize(
                correct_answer
            )
            evaluated.append(
                EvaluatedAnswer(
                    question_id=student_answer.question_id,
                    answer_text=student_answer.answer_text,
                    is_correct=is_correct,
                )
            )
        return evaluated


def _normalize(text: str) -> str:
    return text.strip().casefold()
