import uuid
from datetime import date
from typing import NotRequired, TypedDict

from domain.entities.saved_study_plan import SavedStudyPlan


class PlannerAgentState(TypedDict):
    """State shape for the Planner Agent's future graph, same posture as
    TestAgentState (agents/testmc/models/state.py) and StudyAgentState
    (agents/study/models/state.py): a plain TypedDict, no langgraph import.

    Unlike TestAgentState there is no `action` discriminator: PlannerPipeline
    exposes exactly one operation (run), so there is nothing to dispatch
    between - approval/rejection is ApprovalService's lifecycle, deliberately
    outside this node so a graph can never approve a plan as a side effect
    of creating one.

    Inputs are the raw, unvalidated plan fields - validation belongs to
    PlanInputValidator inside the pipeline, so the state carries what the
    user asked for, not a pre-normalized form."""

    # inputs - the plan-creation request
    user_id: uuid.UUID
    exam_date: date
    daily_hours: float
    subjects: list[str]
    start_date: NotRequired[date | None]

    # output, filled in by PlannerAgentNode
    saved_plan: NotRequired[SavedStudyPlan | None]
