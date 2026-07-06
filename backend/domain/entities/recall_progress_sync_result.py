from dataclasses import dataclass

from domain.entities.recall_pipeline_result import RecallPipelineResult
from domain.entities.topic_progress_record import TopicProgressRecord


@dataclass(frozen=True, slots=True)
class RecallProgressSyncResult:
    """RecallProgressSyncService.sync()'s output: the recall pipeline's own
    result (unchanged - this class never recomputes anything) alongside
    the topic_progress row it just wrote. `created` is True the first
    time a (user, topic) gets a topic_progress row via this path, False
    if an existing row's average_score was overwritten in place - same
    `created` role as TestProgressSyncResult.created /
    RecallCalendarSyncResult.created."""

    recall_result: RecallPipelineResult
    topic_progress: TopicProgressRecord
    created: bool
