from dataclasses import dataclass

from domain.entities.study_progress_record import StudyProgressRecord
from domain.entities.study_session_record import StudySessionRecord
from domain.entities.topic_progress_record import TopicProgressRecord


@dataclass(frozen=True, slots=True)
class StudyTrackingResult:
    """StudyTrackingService's output: the session that was logged and the
    two progress rows as they stand after the update - so a caller can show
    "recorded; chapter now X% / overall now Y%" without re-reading the
    tables. Same result-with-its-persistence shape as SavedStudyPlan and
    RecallPipelineResult."""

    session: StudySessionRecord
    topic_progress: TopicProgressRecord
    overall_progress: StudyProgressRecord
