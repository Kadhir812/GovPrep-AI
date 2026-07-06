import uuid
from datetime import date

from agents.planner.planning.study_plan_generator import StudyPlanGenerator
from domain.entities.saved_study_plan import SavedStudyPlan
from domain.entities.study_plan import PLAN_STATUS_DRAFT
from domain.entities.study_plan_input import StudyPlanInput
from domain.interfaces.daily_plan_repository import IDailyPlanRepository
from domain.interfaces.monthly_plan_repository import IMonthlyPlanRepository
from domain.interfaces.plan_status_repository import IPlanStatusRepository
from domain.interfaces.study_plan_repository import IStudyPlanRepository
from domain.interfaces.unit_of_work import IUnitOfWork
from domain.interfaces.weekly_plan_repository import IWeeklyPlanRepository


class PlannerService:
    """Creates and persists one study plan: receives an already-validated
    StudyPlanInput (see agents/planner/validation/ - this service does not
    revalidate), runs the deterministic planning algorithm
    (agents/planner/planning/), saves the plan and its daily/weekly/monthly
    breakdowns plus the initial plan_status history row in one transaction,
    and returns the saved plan. Plans are created as DRAFT - only
    ApprovalService.approve() (see approval_service.py) moves a plan to
    active."""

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

    async def create_plan(
        self, user_id: uuid.UUID, plan_input: StudyPlanInput, start_date: date | None = None
    ) -> SavedStudyPlan:
        schedule = self._plan_generator.generate(plan_input, start_date=start_date)

        try:
            plan = await self._study_plan_repository.create(
                user_id=user_id,
                exam_date=plan_input.exam_date,
                daily_hours=plan_input.daily_hours,
                subjects=plan_input.subjects,
                status=PLAN_STATUS_DRAFT,
            )
            await self._plan_status_repository.append(plan.id, plan.status)
            await self._daily_plan_repository.create_many(plan.id, schedule.daily_schedule)
            await self._weekly_plan_repository.create_many(plan.id, schedule.weekly_milestones)
            await self._monthly_plan_repository.create_many(plan.id, schedule.monthly_milestones)
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise

        return SavedStudyPlan(plan=plan, schedule=schedule)
