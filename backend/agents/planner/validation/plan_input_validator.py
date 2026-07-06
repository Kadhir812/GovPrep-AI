from datetime import date

from core.exceptions.planner import EmptySubjectsError, InvalidStudyHoursError, PastExamDateError
from domain.entities.study_plan_input import StudyPlanInput

MAX_DAILY_HOURS = 24.0


class PlanInputValidator:
    """Validates the raw inputs a study plan would be generated from and
    returns them as a normalized, immutable StudyPlanInput. Pure validation
    only - no plan generation, no database access, no LLM.

    Boundary choices:
    - exam_date must not be in the past; today itself is allowed (the spec
      rejects *past* dates - a same-day exam is a degenerate but not invalid
      input, and where to draw a minimum-lead-time line is a planning
      concern, not a validation one). "Past" is relative to date.today(),
      i.e. the server's local date.
    - daily_hours must be positive (zero is rejected per spec, and negative
      is worse than zero) and cannot exceed 24 - more hours than a day holds
      is unsatisfiable regardless of any planning algorithm.
    - subjects are stripped, deduplicated case-insensitively (first-seen
      casing wins, same first-seen-order policy as keyword extraction), and
      must leave at least one non-blank entry - so [" ", ""] is rejected as
      empty, not smuggled through as whitespace subjects."""

    def validate(self, exam_date: date, daily_hours: float, subjects: list[str]) -> StudyPlanInput:
        if exam_date < date.today():
            raise PastExamDateError(f"Exam date {exam_date.isoformat()} is in the past")

        if daily_hours <= 0:
            raise InvalidStudyHoursError("Daily study hours must be greater than zero")
        if daily_hours > MAX_DAILY_HOURS:
            raise InvalidStudyHoursError(f"Daily study hours cannot exceed {MAX_DAILY_HOURS:g}")

        normalized_subjects = self._normalize_subjects(subjects)
        if not normalized_subjects:
            raise EmptySubjectsError("At least one subject is required")

        return StudyPlanInput(
            exam_date=exam_date,
            daily_hours=float(daily_hours),
            subjects=normalized_subjects,
        )

    @staticmethod
    def _normalize_subjects(subjects: list[str]) -> tuple[str, ...]:
        normalized: list[str] = []
        seen: set[str] = set()
        for subject in subjects:
            cleaned = subject.strip()
            key = cleaned.casefold()
            if not cleaned or key in seen:
                continue
            seen.add(key)
            normalized.append(cleaned)
        return tuple(normalized)
