import uuid
from datetime import date

from agents.planner.planner_service import PlannerService
from agents.planner.validation.plan_input_validator import PlanInputValidator
from domain.entities.saved_study_plan import SavedStudyPlan


class PlannerPipeline:
    """Orchestrates the Planner Agent's plan-creation workflow: Validate
    Input -> Generate Plan -> Save Draft -> Return Draft. Every step
    delegates to an already-built, standalone stage - PlanInputValidator
    (agents/planner/validation/) and PlannerService (planner_service.py,
    which itself runs StudyPlanGenerator and persists the result) - this
    class only sequences them, the same "purely sequential method calls, no
    LangGraph" shape as every other pipeline in this codebase (see
    agents/testmc/test_pipeline.py, agents/study/study_agent_pipeline.py).

    Validation runs FIRST, on the raw exam_date/daily_hours/subjects, so
    invalid input raises a PlanValidationError subclass before any plan is
    generated or any database row is touched. PlannerService receives only
    the validator's normalized StudyPlanInput and does not revalidate.

    "Generate Plan" and "Save Draft" are one call, not two, inside run():
    PlannerService.create_plan already runs the generator and persists the
    plan + daily/weekly/monthly breakdowns + initial plan_status history row
    in one transaction, so splitting them here would either re-open its
    transaction or duplicate its logic.

    The returned plan is always a DRAFT - this pipeline deliberately has no
    ApprovalService collaborator, so it structurally cannot approve what it
    just created. Moving a draft to active is a separate, explicit
    ApprovalService.approve() call by whoever reviews the draft (see
    approval_service.py)."""

    def __init__(
        self,
        input_validator: PlanInputValidator,
        planner_service: PlannerService,
    ) -> None:
        self._input_validator = input_validator
        self._planner_service = planner_service

    async def run(
        self,
        user_id: uuid.UUID,
        exam_date: date,
        daily_hours: float,
        subjects: list[str],
        start_date: date | None = None,
    ) -> SavedStudyPlan:
        """Validate Input -> Generate Plan -> Save Draft -> Return Draft."""
        plan_input = self._input_validator.validate(
            exam_date=exam_date, daily_hours=daily_hours, subjects=subjects
        )
        return await self._planner_service.create_plan(
            user_id=user_id, plan_input=plan_input, start_date=start_date
        )
