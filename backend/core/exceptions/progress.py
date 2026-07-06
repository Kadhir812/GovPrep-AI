class StudyProgressNotFoundError(Exception):
    """Raised when an update targets a study_progress id that doesn't exist."""


class TopicProgressNotFoundError(Exception):
    """Raised when an update targets a topic_progress id that doesn't exist."""


class DailyStatisticNotFoundError(Exception):
    """Raised when an update targets a daily_statistics id that doesn't exist."""
