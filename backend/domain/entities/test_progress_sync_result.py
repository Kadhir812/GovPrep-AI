from dataclasses import dataclass

from domain.entities.evaluation_result import EvaluationResult
from domain.entities.topic_progress_record import TopicProgressRecord


@dataclass(frozen=True, slots=True)
class TestProgressSyncResult:
    """TestProgressSyncService.sync()'s output: this attempt's own
    EvaluationResult (unchanged - this class never recomputes a score)
    alongside the topic_progress row it just wrote. `created` is True the
    first time a (user, chapter) gets a topic_progress row via this path,
    False if an existing row's average_score was overwritten in place -
    same `created` role as RecallCalendarSyncResult.created."""

    evaluation: EvaluationResult
    topic_progress: TopicProgressRecord
    created: bool
