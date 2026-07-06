import dataclasses
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.progress import (
    get_progress_analytics_service,
    get_progress_pipeline,
    get_study_progress_repository,
    get_topic_progress_repository,
)
from api.v1.schemas.progress import (
    ProgressAnalyticsResponse,
    ProgressSnapshotResponse,
    StudyProgress,
    TopicProgress,
    UpdateScoreRequest,
    UpdateStudyRequest,
    UpdateStudyResponse,
)
from domain.entities.user import User
from domain.interfaces.study_progress_repository import IStudyProgressRepository
from domain.interfaces.topic_progress_repository import ITopicProgressRepository
from services.progress.progress_analytics_service import ProgressAnalyticsService
from services.progress.progress_pipeline import ProgressPipeline

router = APIRouter(prefix="/progress", tags=["progress"])


@router.get("", response_model=ProgressSnapshotResponse)
async def get_progress(
    study_progress_repository: Annotated[IStudyProgressRepository, Depends(get_study_progress_repository)],
    topic_progress_repository: Annotated[ITopicProgressRepository, Depends(get_topic_progress_repository)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProgressSnapshotResponse:
    """The caller's progress rows as they stand - overall roll-up plus every
    per-topic row. Repository-direct: too simple a lookup to justify a new
    service (Test Agent result-endpoint precedent). An untracked user gets
    an empty snapshot (overall null, topics []), not a 404 - rows are
    created lazily on first study, so their absence isn't a client error."""
    overall = await study_progress_repository.get_by_user(current_user.id)
    topics = await topic_progress_repository.list_by_user(current_user.id)
    return ProgressSnapshotResponse(
        overall=StudyProgress.model_validate(overall) if overall else None,
        topics=[TopicProgress.model_validate(topic) for topic in topics],
    )


@router.post("/study", response_model=UpdateStudyResponse, status_code=status.HTTP_201_CREATED)
async def update_study(
    request: UpdateStudyRequest,
    progress_pipeline: Annotated[ProgressPipeline, Depends(get_progress_pipeline)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> UpdateStudyResponse:
    """Record one study event through the full Progress pipeline (see
    progress-pipeline.md): update + save the roll-ups, then return the
    post-save analytics alongside the tracking result."""
    try:
        result = await progress_pipeline.run(
            user_id=current_user.id,
            topic_id=request.topic_id,
            study_hours=request.study_hours,
            completed=request.completed,
            studied_at=request.studied_at,
        )
    except ValueError as exc:
        # StudyTrackingService's own input rules (e.g. whitespace-only
        # topic_id, which passes the schema's min_length) - raised before
        # anything is written.
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    return UpdateStudyResponse.model_validate(result)


@router.patch("/score", response_model=TopicProgress)
async def update_score(
    request: UpdateScoreRequest,
    topic_progress_repository: Annotated[ITopicProgressRepository, Depends(get_topic_progress_repository)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> TopicProgress:
    """Set a topic's rolling average_score, every other field untouched -
    the same load -> dataclasses.replace -> update shape as
    PATCH /recall/schedule/confidence. Persisted by the request session's
    commit-on-success (see db/session/get_db), same as every
    repository-direct endpoint. The topic must have been studied at least
    once (topic_progress rows are created by study events, not scores)."""
    topic = await topic_progress_repository.get_by_user_and_topic(current_user.id, request.topic_id)
    if topic is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No topic progress for topic {request.topic_id!r}",
        )
    updated = await topic_progress_repository.update(
        dataclasses.replace(topic, average_score=request.score)
    )
    return TopicProgress.model_validate(updated)


@router.get("/analytics", response_model=ProgressAnalyticsResponse)
async def get_analytics(
    analytics_service: Annotated[ProgressAnalyticsService, Depends(get_progress_analytics_service)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> ProgressAnalyticsResponse:
    """The caller's analytics snapshot (see progress-analytics.md) -
    read-only, an untracked user gets truthful zeros/None/empty lists."""
    analytics = await analytics_service.get_analytics(current_user.id)
    return ProgressAnalyticsResponse.model_validate(analytics)
