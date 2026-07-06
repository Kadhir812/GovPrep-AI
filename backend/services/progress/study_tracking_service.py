import dataclasses
import uuid
from datetime import datetime

from domain.entities.study_tracking_result import StudyTrackingResult
from domain.interfaces.study_progress_repository import IStudyProgressRepository
from domain.interfaces.study_session_repository import IStudySessionRepository
from domain.interfaces.topic_progress_repository import ITopicProgressRepository
from domain.interfaces.unit_of_work import IUnitOfWork

TOPIC_COMPLETED = 1.0


class StudyTrackingService:
    """Records one study event and rolls it into the progress tables:
    appends the study_sessions row (the append-only source of truth), then
    updates the per-topic and overall current-state rows - study hours,
    completed chapters, study completion, last studied date - all in one
    IUnitOfWork transaction. No analytics: nothing here reads trends,
    averages scores, or aggregates history beyond the one roll-up it
    maintains; average_score and daily_statistics are deliberately not
    touched (they belong to score-tracking/statistics stages, not study
    tracking).

    How each required update happens:
    - study hours: added to topic_progress.study_hours and
      study_progress.study_hours (the session row keeps the raw per-event
      hours).
    - completed chapters: completed=True marks the topic's completion 1.0.
      Completion is a ratchet - studying a finished chapter again never
      un-completes it (completion only ever goes up).
    - study completion: study_progress.completion = completed topics /
      topics tracked so far. The denominator is topics the user has
      *started*, because that's all the schema knows - there is no syllabus
      table defining how many chapters exist in total (same open point as
      progress-database.md's completion-denominator gap).
    - last studied date: set from the session's own studied_at (the
      database default now() unless the caller backfills one), never
      moved backwards - recording an older, forgotten session doesn't make
      "last studied" lie about the more recent one.

    Topic rows are created on first study of a topic; the overall roll-up
    row is created on the user's first study event ever - callers never
    pre-seed progress rows."""

    def __init__(
        self,
        study_session_repository: IStudySessionRepository,
        topic_progress_repository: ITopicProgressRepository,
        study_progress_repository: IStudyProgressRepository,
        unit_of_work: IUnitOfWork,
    ) -> None:
        self._study_session_repository = study_session_repository
        self._topic_progress_repository = topic_progress_repository
        self._study_progress_repository = study_progress_repository
        self._unit_of_work = unit_of_work

    async def record_study(
        self,
        user_id: uuid.UUID,
        topic_id: str,
        study_hours: float,
        completed: bool = False,
        studied_at: datetime | None = None,
    ) -> StudyTrackingResult:
        topic_id = topic_id.strip()
        if not topic_id:
            raise ValueError("topic_id must not be blank")
        if study_hours < 0:
            raise ValueError(f"study_hours must be >= 0, got {study_hours}")

        try:
            session = await self._study_session_repository.create(
                user_id=user_id, topic_id=topic_id, studied_at=studied_at, study_hours=study_hours
            )

            topic_progress = await self._update_topic_progress(
                user_id, topic_id, study_hours, completed, session.studied_at
            )
            overall_progress = await self._update_overall_progress(
                user_id, study_hours, session.studied_at
            )
            await self._unit_of_work.commit()
        except Exception:
            await self._unit_of_work.rollback()
            raise

        return StudyTrackingResult(
            session=session, topic_progress=topic_progress, overall_progress=overall_progress
        )

    async def _update_topic_progress(
        self, user_id: uuid.UUID, topic_id: str, study_hours: float, completed: bool, studied_at: datetime
    ):
        topic = await self._topic_progress_repository.get_by_user_and_topic(user_id, topic_id)
        if topic is None:
            return await self._topic_progress_repository.create(
                user_id=user_id,
                topic_id=topic_id,
                study_hours=study_hours,
                completion=TOPIC_COMPLETED if completed else 0.0,
                last_studied=studied_at,
            )

        return await self._topic_progress_repository.update(
            dataclasses.replace(
                topic,
                study_hours=topic.study_hours + study_hours,
                completion=TOPIC_COMPLETED if completed else topic.completion,
                last_studied=self._latest(topic.last_studied, studied_at),
            )
        )

    async def _update_overall_progress(self, user_id: uuid.UUID, study_hours: float, studied_at: datetime):
        topics = await self._topic_progress_repository.list_by_user(user_id)
        completed_topics = sum(1 for t in topics if t.completion >= TOPIC_COMPLETED)
        study_completion = completed_topics / len(topics)  # topics is never empty here: the
        # topic row for this very event was created/updated above

        overall = await self._study_progress_repository.get_by_user(user_id)
        if overall is None:
            return await self._study_progress_repository.create(
                user_id=user_id,
                study_hours=study_hours,
                completion=study_completion,
                last_studied=studied_at,
            )

        return await self._study_progress_repository.update(
            dataclasses.replace(
                overall,
                study_hours=overall.study_hours + study_hours,
                completion=study_completion,
                last_studied=self._latest(overall.last_studied, studied_at),
            )
        )

    @staticmethod
    def _latest(current: datetime | None, candidate: datetime) -> datetime:
        return candidate if current is None else max(current, candidate)
