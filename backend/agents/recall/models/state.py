import uuid
from datetime import date
from typing import NotRequired, TypedDict

from domain.entities.recall_pipeline_result import RecallPipelineResult


class RecallAgentState(TypedDict):
    """State shape for the Recall Agent's future graph, same posture as
    PlannerAgentState / TestAgentState: a plain TypedDict, no langgraph
    import.

    No `action` discriminator: RecallPipeline exposes exactly one operation
    (run), so there is nothing to dispatch between - recording a completed
    revision or editing confidence are API-level flows
    (see recall-api.md), deliberately outside this node."""

    # inputs - the recall request
    user_id: uuid.UUID
    topic_id: str
    reference_date: NotRequired[date | None]

    # output, filled in by RecallAgentNode; the saved schedule is
    # recall_result.schedule, the recommendation it came from sits beside it
    recall_result: NotRequired[RecallPipelineResult | None]
