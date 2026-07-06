import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from agents.planner.approval_service import ApprovalService
from agents.planner.plan_deletion_service import PlanDeletionService
from agents.planner.planner_pipeline import PlannerPipeline
from api.v1.dependencies.auth import get_current_user
from api.v1.dependencies.plans import (
    get_approval_service,
    get_plan_deletion_service,
    get_planner_pipeline,
    get_study_plan_repository,
)
from api.v1.schemas.plans import CreatePlanRequest, SavedStudyPlanResponse, StudyPlanResponse
from core.exceptions.planner import InvalidPlanTransitionError, PlanNotFoundError, PlanValidationError
from domain.entities.user import User
from domain.interfaces.study_plan_repository import IStudyPlanRepository

router = APIRouter(prefix="/plans", tags=["plans"])


@router.post("", response_model=SavedStudyPlanResponse, status_code=status.HTTP_201_CREATED)
async def create_plan(
    request: CreatePlanRequest,
    planner_pipeline: Annotated[PlannerPipeline, Depends(get_planner_pipeline)],
    current_user: Annotated[User, Depends(get_current_user)],
) -> SavedStudyPlanResponse:
    """Validate Input -> Generate Plan -> Save Draft -> Return Draft. The
    plan comes back as `draft` - approval is a separate, explicit call to
    POST /{plan_id}/approve, never automatic."""
    try:
        saved = await planner_pipeline.run(
            user_id=current_user.id,
            exam_date=request.exam_date,
            daily_hours=request.daily_hours,
            subjects=request.subjects,
        )
    except PlanValidationError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc

    return SavedStudyPlanResponse.model_validate(saved)


@router.get("/{plan_id}", response_model=StudyPlanResponse)
async def get_plan(
    plan_id: uuid.UUID,
    study_plan_repository: Annotated[IStudyPlanRepository, Depends(get_study_plan_repository)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> StudyPlanResponse:
    plan = await study_plan_repository.get_by_id(plan_id)
    if plan is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=f"Study plan {plan_id} not found")
    return StudyPlanResponse.model_validate(plan)


@router.post("/{plan_id}/approve", response_model=StudyPlanResponse)
async def approve_plan(
    plan_id: uuid.UUID,
    approval_service: Annotated[ApprovalService, Depends(get_approval_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> StudyPlanResponse:
    try:
        plan = await approval_service.approve(plan_id)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidPlanTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return StudyPlanResponse.model_validate(plan)


@router.post("/{plan_id}/reject", response_model=StudyPlanResponse)
async def reject_plan(
    plan_id: uuid.UUID,
    approval_service: Annotated[ApprovalService, Depends(get_approval_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> StudyPlanResponse:
    try:
        plan = await approval_service.reject(plan_id)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidPlanTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return StudyPlanResponse.model_validate(plan)


@router.delete("/{plan_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_plan(
    plan_id: uuid.UUID,
    plan_deletion_service: Annotated[PlanDeletionService, Depends(get_plan_deletion_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> None:
    """Deletes this plan and every trace of the owning user's progress and
    recall history (see PlanDeletionService's docstring for why that's the
    correct scope, not an accident) - not just this one plan's rows."""
    try:
        await plan_deletion_service.delete(plan_id)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.post("/{plan_id}/regenerate", response_model=SavedStudyPlanResponse)
async def regenerate_plan(
    plan_id: uuid.UUID,
    approval_service: Annotated[ApprovalService, Depends(get_approval_service)],
    _current_user: Annotated[User, Depends(get_current_user)],
) -> SavedStudyPlanResponse:
    try:
        saved = await approval_service.regenerate(plan_id)
    except PlanNotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except InvalidPlanTransitionError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    return SavedStudyPlanResponse.model_validate(saved)
