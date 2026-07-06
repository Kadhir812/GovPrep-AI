class RecallScheduleNotFoundError(Exception):
    """Raised when an update targets a recall_schedule id that doesn't
    exist."""


class InsufficientRecallHistoryError(Exception):
    """Raised when a recall recommendation is requested for a (user, topic)
    with no revision history at all - there is no performance data to
    compute a forgetting trend or an adaptive interval from, and fabricating
    a first-revision policy is a product decision the Recall service
    deliberately doesn't make."""
