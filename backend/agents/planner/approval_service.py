import uuid
from datetime import date

from agents.planner.planning.study_plan_generator import StudyPlanGenerator
from core.exceptions.planner import InvalidPlanTransitionError, PlanNotFoundError
from domain.entities.saved_study_plan import SavedStudyPlan
from domain.entities.study_plan import (
    PLAN_STATUS_ACTIVE,
    PLAN_STATUS_DRAFT,
    PLAN_STATUS_REJECTED,
    StudyPlan,
)
from domain.entities.study_plan_input import StudyPlanInput
from domain.interfaces.daily_plan_repository import IDailyPlanRepository
from domain.interfaces.monthly_plan_repository import IMonthlyPlanRepository
from domain.interfaces.plan_status_repository import IPlanStatusRepository
from domain.interfaces.study_plan_repository import IStudyPlanRepository
from domain.interfaces.unit_of_work import IUnitOfWork
from domain.interfaces.weekly_plan_repository import IWeeklyPlanRepository


class ApprovalService:
    """Owns the study-plan approval lifecycle: plans are created as draft
    (see planner_service.py) and only this service's approve() makes one
    active. Transition rules are strict - a disallowed action raises
    InvalidPlanTransitionError rather than silently no-oping:

        approve:     draft -> active
        reject:      draft -> rejected
        regenerate:  draft | rejected -> draft (schedule rebuilt in place)

    An active plan is locked - it can't be re-approved, rejected, or
    regenerated. Every transition appends a plan_status history row and
    commits in one transaction. No calendar integration and no MCP anywhere
    in this service."""

    def __init__(
        self,
        plan_generator: StudyPlanGenerator,
        study_plan_repository: IStudyPlanRepository,
        daily_plan_repository: IDailyPlanRepository,
        weekly_plan_repository: IWeeklyPlanRepository,
        monthly_plan_repository: IMonthlyPlanRepository,
        plan_status_repository: IPlanStatusRepository,
        unit_of_work: IUnitOfWork,
    ) -> None:
        self._plan_generator = plan_generator
        self._study_plan_repository = study_plan_repository
        self._daily_plan_repository = daily_plan_repository
        self._weekly_plan_repository = weekly_plan_repository
        self._monthly_plan_repository = monthly_plan_repository
        self._plan_status_repository = plan_status_repository
        self._unit_of_work = unit_of_work

    async def approve(self, plan_id: uuid.UUID) -> StudyPlan:
        plan = await self._get_or_raise(plan_id)
        self._require_status(plan, allowed={PLAN_STATUS_DRAFT}, action="approve")
        return await self._transition(plan_id, PLAN_STATUS_ACTIVE)

    async def reject(self, plan_id: uuid.UUID) -> StudyPlan:
        plan = await self._get_or_raise(plan_id)
        self._require_status(plan, allowed={PLAN_STATUS_DRAFT}, action="reject")
        return await self._transition(plan_id, PLAN_STATUS_REJECTED)

    async def regenerate(self, plan_id: uuid.UUID, start_date: date | None = None) -> SavedStudyPlan:
        """Rebuilds the plan's schedule in place from its stored inputs
        (exam_date/daily_hours/subjects): deletes the existing
        daily/weekly/monthly rows and inserts freshly generated ones -
        delete-then-recreate, the same reprocessing model as re-chunking a
        document (see metadata-storage.md). A rejected plan returns to
        draft; a draft plan stays draft."""
        plan = await self._get_or_raise(plan_id)
        self._require_status(plan, allowed={PLAN_STATUS_DRAFT, PLAN_STATUS_REJECTED}, action="regenerate")

        plan_input = StudyPlanInput(
            exam_date=plan.exam_date, daily_hours=plan.daily_hours, subjects=plan.subjects
        )
        schedule = self._plan_generator.generate(plan_input, start_date=start_date)

        try:
            await self._daily_plan_repository.delete_by_study_plan_id(plan_id)
            await self._weekly_plan_repository.delete_by_study_plan_id(plan_id)
            await self._monthly_plan_repository.delete_by_study_plan_id(plan_id)

            await self._daily_plan_repository.create_many(plan_id, schedule.daily_schedule)
            await self._weekly_plan_repository.create_many(plan_id, schedule.weekly_milestones)
            await self._monthly_plan_repository.create_many(plan_id, schedule.monthly_milestones)

            if plan.status != PLAN_STATUS_DRAFT:
                plan = await self._study_plan_repository.update_status(plan_id, PLAN_STATUS_DRAFT)
                await self._plan_status_repository.append(plan_id, PLAN_STATUS_DRAFT)
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise

        return SavedStudyPlan(plan=plan, schedule=schedule)

    async def _transition(self, plan_id: uuid.UUID, status: str) -> StudyPlan:
        try:
            updated = await self._study_plan_repository.update_status(plan_id, status)
            await self._plan_status_repository.append(plan_id, status)
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise
        return updated

    async def _get_or_raise(self, plan_id: uuid.UUID) -> StudyPlan:
        plan = await self._study_plan_repository.get_by_id(plan_id)
        if plan is None:
            raise PlanNotFoundError(f"Study plan {plan_id} not found")
        return plan

    @staticmethod
    def _require_status(plan: StudyPlan, allowed: set[str], action: str) -> None:
        if plan.status not in allowed:
            raise InvalidPlanTransitionError(
                f"Cannot {action} plan {plan.id}: status is {plan.status!r}, requires one of {sorted(allowed)}"
            )
