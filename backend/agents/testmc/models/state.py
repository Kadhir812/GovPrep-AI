import uuid
from typing import Literal, NotRequired, TypedDict

from agents.testmc.models.test_pipeline_result import TestPipelineResult
from domain.entities.generated_test import GeneratedTest
from domain.entities.student_answer import StudentAnswer


class TestAgentState(TypedDict):
    action: Literal["generate", "submit"]

    # "generate" action inputs
    chapter: NotRequired[str | None]
    subject: NotRequired[str | None]
    difficulty: NotRequired[str | None]
    question_count: NotRequired[int | None]

    # "submit" action inputs
    test_id: NotRequired[uuid.UUID | None]
    user_id: NotRequired[uuid.UUID | None]
    student_answers: NotRequired[list[StudentAnswer]]

    # outputs, filled in by TestAgentNode depending on which action ran
    generated_test: NotRequired[GeneratedTest | None]
    pipeline_result: NotRequired[TestPipelineResult | None]
