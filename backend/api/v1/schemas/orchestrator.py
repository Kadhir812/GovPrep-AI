import uuid
from typing import Any, Literal

from pydantic import BaseModel, Field


class OrchestratorQueryRequest(BaseModel):
    """One request into the Orchestrator Graph. `intent` selects which
    per-agent graph runs (`graphs/orchestrator_graph.py`'s `route_by_agent`
    reads it as `GraphState["agent"]` - the route maps the field name,
    the routing key itself is unchanged). `metadata` carries whatever the
    target agent's own graph needs beyond `query` (e.g. Planner's
    exam_date/daily_hours/subjects, Test's chapter/subject/difficulty/
    question_count/student_answers, Recall's topic_id/reference_date) -
    this schema has no per-agent shape of its own; defining one per agent
    here would duplicate what each agent's own request schema
    (StudyQueryRequest, CreateTestRequest, ...) already validates.

    `user_id` is accepted here for schema-shape completeness but is not
    trusted: the route still builds `GraphState["user_id"]` from the
    authenticated caller (`get_current_user`), never from this field -
    the same "user_id from the token, never the request body" posture
    every other route in this app already has, so an authenticated caller
    can never act on another user's data by setting a different value
    here. Present, but silently ignored by the route - not wired to
    anything downstream."""

    intent: Literal["study", "planner", "test", "recall"]
    query: str = ""
    user_id: uuid.UUID | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class OrchestratorQueryResponse(BaseModel):
    """The Orchestrator Graph's terminal state, minimally reshaped:
    `intent` (which per-agent graph ran) and `response` (that graph's own
    result). `response` is deliberately `Any` rather than a per-agent
    schema - it's one of several different dataclasses depending on
    `intent` (`StudyAgentResponse`, `PlanCalendarSyncResult`,
    `TestProgressSyncResult`, `RecallCalendarSyncResult`), and defining a
    schema per agent here would duplicate the field-by-field mapping each
    agent's own route already does. The route pre-serializes it through
    FastAPI's own `jsonable_encoder` before this model ever sees it, so
    this field always holds plain JSON-safe data (dict/list/str/number/
    bool/None) by the time it's assigned - never a raw dataclass Pydantic
    would have to guess how to serialize itself."""

    intent: Literal["study", "planner", "test", "recall"]
    response: Any
