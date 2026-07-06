from typing import Annotated

from fastapi import Depends
from langgraph.graph.state import CompiledStateGraph

from agents.orchestrator.planner_calendar_sync_service import PlannerCalendarSyncService
from agents.orchestrator.recall_calendar_sync_service import RecallCalendarSyncService
from agents.orchestrator.recall_progress_sync_service import RecallProgressSyncService
from agents.orchestrator.test_progress_sync_service import TestProgressSyncService
from agents.planner.approval_service import ApprovalService
from agents.planner.planner_pipeline import PlannerPipeline
from agents.recall.recall_pipeline import RecallPipeline
from agents.study.study_agent_pipeline import StudyAgentPipeline
from agents.testmc.analytics.analytics_service import AnalyticsService
from agents.testmc.evaluation.evaluation_service import EvaluationService
from agents.testmc.generation.test_generator_service import TestGeneratorService
from agents.testmc.test_pipeline import TestPipeline
from api.v1.dependencies.calendar import get_planner_calendar_sync_service, get_recall_calendar_sync_service
from api.v1.dependencies.plans import get_approval_service, get_planner_pipeline
from api.v1.dependencies.progress import get_topic_progress_repository
from api.v1.dependencies.recall import get_recall_pipeline
from api.v1.dependencies.study import get_study_agent_pipeline
from api.v1.dependencies.tests import get_analytics_service, get_evaluation_service, get_test_generator_service
from domain.interfaces.topic_progress_repository import ITopicProgressRepository
from graphs.orchestrator_graph import build_orchestrator_graph
from graphs.planner_graph import build_planner_graph
from graphs.recall_graph import build_recall_graph
from graphs.study_graph import build_study_graph
from graphs.test_graph import build_test_graph


def get_test_pipeline(
    test_generator_service: Annotated[TestGeneratorService, Depends(get_test_generator_service)],
    evaluation_service: Annotated[EvaluationService, Depends(get_evaluation_service)],
    analytics_service: Annotated[AnalyticsService, Depends(get_analytics_service)],
) -> TestPipeline:
    """Composes `TestPipeline` from exactly the three services
    `POST /tests`/`POST /tests/{id}/submit`/`GET .../analytics` already
    use individually (api/v1/routes/tests.py calls each service directly,
    never through `TestPipeline` - this is the first caller that does).
    No new service logic - `TestPipeline` itself only sequences these
    three, unchanged."""
    return TestPipeline(
        test_generator_service=test_generator_service,
        evaluation_service=evaluation_service,
        analytics_service=analytics_service,
    )


def get_test_progress_sync_service(
    topic_progress_repository: Annotated[ITopicProgressRepository, Depends(get_topic_progress_repository)],
) -> TestProgressSyncService:
    return TestProgressSyncService(topic_progress_repository=topic_progress_repository)


def get_recall_progress_sync_service(
    topic_progress_repository: Annotated[ITopicProgressRepository, Depends(get_topic_progress_repository)],
) -> RecallProgressSyncService:
    return RecallProgressSyncService(topic_progress_repository=topic_progress_repository)


def get_study_graph(
    study_pipeline: Annotated[StudyAgentPipeline, Depends(get_study_agent_pipeline)],
) -> CompiledStateGraph:
    return build_study_graph(study_pipeline)


def get_planner_graph(
    planner_pipeline: Annotated[PlannerPipeline, Depends(get_planner_pipeline)],
    approval_service: Annotated[ApprovalService, Depends(get_approval_service)],
    planner_calendar_sync_service: Annotated[
        PlannerCalendarSyncService, Depends(get_planner_calendar_sync_service)
    ],
) -> CompiledStateGraph:
    return build_planner_graph(planner_pipeline, approval_service, planner_calendar_sync_service)


def get_test_graph(
    test_pipeline: Annotated[TestPipeline, Depends(get_test_pipeline)],
    test_progress_sync_service: Annotated[TestProgressSyncService, Depends(get_test_progress_sync_service)],
) -> CompiledStateGraph:
    return build_test_graph(test_pipeline, test_progress_sync_service)


def get_recall_graph(
    recall_pipeline: Annotated[RecallPipeline, Depends(get_recall_pipeline)],
    recall_progress_sync_service: Annotated[RecallProgressSyncService, Depends(get_recall_progress_sync_service)],
    recall_calendar_sync_service: Annotated[
        RecallCalendarSyncService, Depends(get_recall_calendar_sync_service)
    ],
) -> CompiledStateGraph:
    return build_recall_graph(recall_pipeline, recall_progress_sync_service, recall_calendar_sync_service)


def get_orchestrator_graph(
    study_graph: Annotated[CompiledStateGraph, Depends(get_study_graph)],
    planner_graph: Annotated[CompiledStateGraph, Depends(get_planner_graph)],
    test_graph: Annotated[CompiledStateGraph, Depends(get_test_graph)],
    recall_graph: Annotated[CompiledStateGraph, Depends(get_recall_graph)],
) -> CompiledStateGraph:
    """Composes one request's Orchestrator Graph exactly as
    `graphs/orchestrator_graph.py` expects: the four already-compiled
    per-agent graphs. Each one's own dependency chain resolves `get_db`
    independently, but FastAPI caches a dependency's result per request by
    default, so every nested `Depends(get_db)` below still resolves to the
    same one `AsyncSession` for this request - the same implicit sharing
    every other multi-service `get_*` function in this package already
    relies on."""
    return build_orchestrator_graph(study_graph, planner_graph, test_graph, recall_graph)
