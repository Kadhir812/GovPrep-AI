from dataclasses import dataclass

from domain.entities.study_plan import StudyPlan
from domain.entities.study_schedule import GeneratedStudyPlan


@dataclass(frozen=True, slots=True)
class SavedStudyPlan:
    plan: StudyPlan
    schedule: GeneratedStudyPlan
