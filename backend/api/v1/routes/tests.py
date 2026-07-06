import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from agents.orchestrator.test_progress_sync_service import TestProgressSyncService
from agents.testmc.analytics.analytics_service import AnalyticsService
from agents.testmc.instrumentation.instrumented_evaluation_service import InstrumentedEvaluationService
from agents.testmc.instrumentation.instrumented_test_generator_service import InstrumentedTestGeneratorService
from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.orchestrator import get_test_progress_sync_service
from api.v1.dependencies.tests import (
    get_analytics_service,
    get_evaluation_service,
    get_score_repository,
    get_test_attempt_repository,
    get_test_generator_service,
)
from api.v1.schemas.progress import TopicProgress
from api.v1.schemas.tests import (
    AnalyticsResponse,
    CreateTestRequest,
    CreateTestResponse,
    DifficultyBreakdownResponse,
    QuestionResponse,
    ResultResponse,
    SubmitTestRequest,
    SubmitTestResponse,
    SyncTestProgressRequest,
)
from core.exceptions.embedding import EmbeddingError
from core.exceptions.test_attempt import TestAttemptNotFoundError, TestAttemptNotScoredError
from core.exceptions.test_generation import TestGenerationError
from domain.entities.evaluation_result import EvaluationResult
from domain.entities.student_answer import StudentAnswer
from domain.entities.user import User
from domain.interfaces.score_repository import IScoreRepository
from domain.interfaces.test_attempt_repository import ITestAttemptRepository

router = APIRouter(prefix="/tests", tags=["tests"])


@router.post("", response_model=CreateTestResponse, status_code=status.HTTP_201_CREATED)
async def create_test(
    request: CreateTestRequest,
    test_generator_service: Annotated[InstrumentedTestGeneratorService, Depends(get_test_generator_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> CreateTestResponse:
    try:
        generated_test = await test_generator_service.generate(
            chapter=request.chapter,
            subject=request.subject,
            difficulty=request.difficulty,
            question_count=request.question_count,
        )
    except (EmbeddingError, TestGenerationError) as exc:
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc

    return CreateTestResponse(
        test_id=generated_test.test.id,
        title=generated_test.test.title,
        topic=generated_test.test.topic,
        total_questions=generated_test.test.total_questions,
        questions=[QuestionResponse.model_validate(question) for question in generated_test.questions],
    )


@router.post("/{test_id}/submit", response_model=SubmitTestResponse)
async def submit_test(
    test_id: uuid.UUID,
    request: SubmitTestRequest,
    evaluation_service: Annotated[InstrumentedEvaluationService, Depends(get_evaluation_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> SubmitTestResponse:
    student_answers = [
        StudentAnswer(question_id=answer.question_id, answer_text=answer.answer_text)
        for answer in request.student_answers
    ]
    result = await evaluation_service.evaluate(
        test_id=test_id, user_id=current_user.id, student_answers=student_answers
    )
    return SubmitTestResponse(
        attempt_id=result.attempt_id,
        score=result.score,
        correct=result.correct,
        wrong=result.wrong,
        percentage=result.percentage,
    )


@router.get("/attempts/{attempt_id}/result", response_model=ResultResponse)
async def get_result(
    attempt_id: uuid.UUID,
    test_attempt_repository: Annotated[ITestAttemptRepository, Depends(get_test_attempt_repository)],
    score_repository: Annotated[IScoreRepository, Depends(get_score_repository)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> ResultResponse:
    test_attempt = await test_attempt_repository.get_by_id(attempt_id)
    if test_attempt is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Test attempt {attempt_id} not found")

    score = await score_repository.get_by_test_attempt_id(attempt_id)
    if score is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Test attempt {attempt_id} has not been scored yet"
        )

    return ResultResponse(
        attempt_id=attempt_id,
        score=score.correct_answers,
        correct=score.correct_answers,
        wrong=score.total_questions - score.correct_answers,
        percentage=score.score_percent,
    )


@router.post("/attempts/{attempt_id}/sync-progress", response_model=TopicProgress)
async def sync_attempt_progress(
    attempt_id: uuid.UUID,
    request: SyncTestProgressRequest,
    test_attempt_repository: Annotated[ITestAttemptRepository, Depends(get_test_attempt_repository)],
    score_repository: Annotated[IScoreRepository, Depends(get_score_repository)],
    test_progress_sync_service: Annotated[TestProgressSyncService, Depends(get_test_progress_sync_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> TopicProgress:
    """Get-or-creates the caller's topic_progress row for `request.chapter`
    and sets its average_score from this attempt's score - unlike
    PATCH /progress/score, this never 404s for a topic that's never been
    studied before (see TestProgressSyncService, test-progress-integration.md).
    The evaluation is re-derived from the stored test_attempt/score rows
    rather than trusted from the request body, so a caller can't write an
    arbitrary score under their own name."""
    test_attempt = await test_attempt_repository.get_by_id(attempt_id)
    if test_attempt is None or test_attempt.user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Test attempt {attempt_id} not found")

    score = await score_repository.get_by_test_attempt_id(attempt_id)
    if score is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Test attempt {attempt_id} has not been scored yet"
        )

    evaluation = EvaluationResult(
        attempt_id=attempt_id,
        score=score.correct_answers,
        correct=score.correct_answers,
        wrong=score.total_questions - score.correct_answers,
        percentage=score.score_percent,
    )
    result = await test_progress_sync_service.sync(
        user_id=current_user.id, chapter=request.chapter, evaluation=evaluation
    )
    return TopicProgress.model_validate(result.topic_progress)


@router.get("/attempts/{attempt_id}/analytics", response_model=AnalyticsResponse)
async def get_analytics(
    attempt_id: uuid.UUID,
    analytics_service: Annotated[AnalyticsService, Depends(get_analytics_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> AnalyticsResponse:
    try:
        result = await analytics_service.get_analytics(attempt_id)
    except TestAttemptNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except TestAttemptNotScoredError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc

    return AnalyticsResponse(
        score=result.score,
        accuracy=result.accuracy,
        weak_topics=list(result.weak_topics),
        strong_topics=list(result.strong_topics),
        difficulty_breakdown=[
            DifficultyBreakdownResponse.model_validate(entry) for entry in result.difficulty_breakdown
        ],
    )
