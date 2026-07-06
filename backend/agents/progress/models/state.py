import uuid
from datetime import datetime
from typing import NotRequired, TypedDict

from domain.entities.progress_pipeline_result import ProgressPipelineResult


class ProgressAgentState(TypedDict):
    """State shape for the Progress node's future graph, same posture as
    PlannerAgentState / RecallAgentState: a plain TypedDict, no langgraph
    import.

    No `action` discriminator: ProgressPipeline exposes exactly one
    operation (run), so there is nothing to dispatch between - reading
    progress, setting a topic's score, or reading analytics alone are
    API-level flows (see progress-api.md), deliberately outside this node."""

    # inputs - the study update
    user_id: uuid.UUID
    topic_id: str
    study_hours: float
    completed: NotRequired[bool]
    studied_at: NotRequired[datetime | None]

    # output, filled in by ProgressAgentNode; the analytics snapshot is
    # progress_result.analytics, the tracking result it came from sits
    # beside it
    progress_result: NotRequired[ProgressPipelineResult | None]
