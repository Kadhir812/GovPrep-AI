class PlanValidationError(Exception):
    """Base for all planner input validation failures, so a caller can catch
    the family with one except clause (same pattern as upload.py's
    per-reason exceptions behind one endpoint)."""


class PastExamDateError(PlanValidationError):
    pass


class InvalidStudyHoursError(PlanValidationError):
    pass


class EmptySubjectsError(PlanValidationError):
    pass


class PlanNotFoundError(Exception):
    pass


class InvalidPlanTransitionError(Exception):
    """Raised when an approval action is applied to a plan whose current
    status doesn't allow it (e.g. approving an already-active plan)."""
