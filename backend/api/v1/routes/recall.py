import dataclasses
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status

from agents.recall.recall_pipeline import RecallPipeline
from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.recall import (
    get_recall_pipeline,
    get_recall_schedule_repository,
    get_revision_history_repository,
)
from api.v1.schemas.recall import (
    CompleteRevisionRequest,
    CompleteRevisionResponse,
    GenerateRecallRequest,
    RecallRecommendationResponse,
    RecallResultResponse,
    RecallSchedule,
    RevisionResult,
    UpdateConfidenceRequest,
)
from core.exceptions.recall import InsufficientRecallHistoryError
from domain.entities.user import User
from domain.interfaces.recall_schedule_repository import IRecallScheduleRepository
from domain.interfaces.revision_history_repository import IRevisionHistoryRepository

router = APIRouter(prefix="/recall", tags=["recall"])


@router.post("/generate", response_model=RecallResultResponse)
async def generate_recall(
    request: GenerateRecallRequest,
    recall_pipeline: Annotated[RecallPipeline, Depends(get_recall_pipeline)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> RecallResultResponse:
    """Run the full recall workflow for one of the caller's topics: load
    history -> trend -> next revision -> save schedule (see
    recall-pipeline.md)."""
    try:
        result = await recall_pipeline.run(user_id=current_user.id, topic_id=request.topic_id)
    except InsufficientRecallHistoryError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    return RecallResultResponse.model_validate(result)


@router.get("/schedule", response_model=RecallSchedule)
async def get_schedule(
    topic_id: Annotated[str, Query(min_length=1, max_length=255)],
    schedule_repository: Annotated[IRecallScheduleRepository, Depends(get_recall_schedule_repository)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> RecallSchedule:
    schedule = await schedule_repository.get_by_user_and_topic(current_user.id, topic_id)
    if schedule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"No recall schedule for topic {topic_id!r}"
        )
    return RecallSchedule.model_validate(schedule)


@router.patch("/schedule/confidence", response_model=RecallSchedule)
async def update_confidence(
    request: UpdateConfidenceRequest,
    schedule_repository: Annotated[IRecallScheduleRepository, Depends(get_recall_schedule_repository)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> RecallSchedule:
    """Set the schedule row's rolling self-reported confidence. Persisted by
    the request session's commit-on-success (see db/session/get_db), same as
    every repository-direct endpoint."""
    schedule = await schedule_repository.get_by_user_and_topic(current_user.id, request.topic_id)
    if schedule is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"No recall schedule for topic {request.topic_id!r}"
        )
    updated = await schedule_repository.update(
        dataclasses.replace(schedule, confidence=request.confidence)
    )
    return RecallSchedule.model_validate(updated)


@router.post("/revisions", response_model=CompleteRevisionResponse, status_code=status.HTTP_201_CREATED)
async def mark_revision_complete(
    request: CompleteRevisionRequest,
    revision_repository: Annotated[IRevisionHistoryRepository, Depends(get_revision_history_repository)],
    recall_pipeline: Annotated[RecallPipeline, Depends(get_recall_pipeline)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> CompleteRevisionResponse:
    """Record a completed revision and reschedule: appends the
    revision_history row, then runs the recall pipeline so the new outcome
    immediately produces the next revision date. Both share the request
    session, so the pipeline's history load sees the row just recorded and
    its commit persists them together."""
    revision = await revision_repository.create(
        user_id=current_user.id,
        topic_id=request.topic_id,
        accuracy=request.accuracy,
        confidence=request.confidence,
    )
    result = await recall_pipeline.run(user_id=current_user.id, topic_id=request.topic_id)
    return CompleteRevisionResponse(
        revision=RevisionResult.model_validate(revision),
        recommendation=RecallRecommendationResponse.model_validate(result.recommendation),
        schedule=RecallSchedule.model_validate(result.schedule),
    )
