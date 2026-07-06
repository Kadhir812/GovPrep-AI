from collections import defaultdict
from datetime import date, timedelta

from domain.entities.study_plan_input import StudyPlanInput
from domain.entities.study_schedule import (
    DAY_TYPE_MOCK_TEST,
    DAY_TYPE_REVISION,
    DAY_TYPE_STUDY,
    GeneratedStudyPlan,
    MonthlyMilestone,
    PlannedDay,
    WeeklyMilestone,
)

# Positions within each 7-day block (relative to the plan's start, not
# calendar weekdays - no calendar integration by design): five study days,
# then one revision day, then one mock test day.
_REVISION_POSITION = 5
_MOCK_TEST_POSITION = 6
_WEEK_LENGTH = 7


class StudyPlanGenerator:
    """Deterministic study planning algorithm: turns a validated
    StudyPlanInput (see agents/planner/validation/) into a full daily
    schedule plus weekly and monthly milestones. Pure arithmetic - no LLM,
    no calendar service, no database access, no randomness.

    Plan horizon: start_date (default today) through the day before the
    exam - the exam day itself is never scheduled. An exam on start_date
    (allowed by validation) yields an empty plan rather than raising.

    Weekly structure: each 7-day block relative to the start is five study
    days, then one revision day (position 6), then one mock test day
    (position 7). A trailing partial week keeps whichever positions exist,
    so a plan shorter than six days is all study days - there's no full
    week to reserve from.

    Even workload: study days rotate round-robin through the subjects in
    input order, so per-subject study-day counts never differ by more than
    one. Every scheduled day carries the same daily_hours; revision days
    cover all subjects (subject=None), mock test days are full-length
    tests."""

    def generate(self, plan_input: StudyPlanInput, start_date: date | None = None) -> GeneratedStudyPlan:
        start = start_date if start_date is not None else date.today()
        total_days = (plan_input.exam_date - start).days
        if total_days <= 0:
            return GeneratedStudyPlan(daily_schedule=(), weekly_milestones=(), monthly_milestones=())

        daily_schedule = self._build_daily_schedule(plan_input, start, total_days)
        return GeneratedStudyPlan(
            daily_schedule=daily_schedule,
            weekly_milestones=self._build_weekly_milestones(daily_schedule, start),
            monthly_milestones=self._build_monthly_milestones(daily_schedule),
        )

    @staticmethod
    def _build_daily_schedule(plan_input: StudyPlanInput, start: date, total_days: int) -> tuple[PlannedDay, ...]:
        days: list[PlannedDay] = []
        study_day_index = 0
        for day_index in range(total_days):
            plan_date = start + timedelta(days=day_index)
            position = day_index % _WEEK_LENGTH

            if position == _REVISION_POSITION:
                day_type, subject = DAY_TYPE_REVISION, None
            elif position == _MOCK_TEST_POSITION:
                day_type, subject = DAY_TYPE_MOCK_TEST, None
            else:
                day_type = DAY_TYPE_STUDY
                subject = plan_input.subjects[study_day_index % len(plan_input.subjects)]
                study_day_index += 1

            days.append(
                PlannedDay(plan_date=plan_date, day_type=day_type, subject=subject, hours=plan_input.daily_hours)
            )
        return tuple(days)

    @staticmethod
    def _build_weekly_milestones(daily_schedule: tuple[PlannedDay, ...], start: date) -> tuple[WeeklyMilestone, ...]:
        weeks: dict[int, list[PlannedDay]] = defaultdict(list)
        for day in daily_schedule:
            weeks[(day.plan_date - start).days // _WEEK_LENGTH].append(day)

        milestones: list[WeeklyMilestone] = []
        for week_index in sorted(weeks):
            week_days = weeks[week_index]
            study_days = [day for day in week_days if day.day_type == DAY_TYPE_STUDY]
            revision_day = next((day.plan_date for day in week_days if day.day_type == DAY_TYPE_REVISION), None)
            mock_test_day = next((day.plan_date for day in week_days if day.day_type == DAY_TYPE_MOCK_TEST), None)

            milestones.append(
                WeeklyMilestone(
                    week_number=week_index + 1,
                    week_start=week_days[0].plan_date,
                    week_end=week_days[-1].plan_date,
                    subjects=_unique_subjects(study_days),
                    revision_day=revision_day,
                    mock_test_day=mock_test_day,
                    total_study_hours=sum(day.hours for day in study_days),
                )
            )
        return tuple(milestones)

    @staticmethod
    def _build_monthly_milestones(daily_schedule: tuple[PlannedDay, ...]) -> tuple[MonthlyMilestone, ...]:
        months: dict[date, list[PlannedDay]] = defaultdict(list)
        for day in daily_schedule:
            months[day.plan_date.replace(day=1)].append(day)

        return tuple(
            MonthlyMilestone(
                month_start=month_start,
                subjects=_unique_subjects([day for day in months[month_start] if day.day_type == DAY_TYPE_STUDY]),
                total_study_hours=sum(
                    day.hours for day in months[month_start] if day.day_type == DAY_TYPE_STUDY
                ),
            )
            for month_start in sorted(months)
        )


def _unique_subjects(study_days: list[PlannedDay]) -> tuple[str, ...]:
    subjects: list[str] = []
    seen: set[str] = set()
    for day in study_days:
        if day.subject and day.subject not in seen:
            seen.add(day.subject)
            subjects.append(day.subject)
    return tuple(subjects)
