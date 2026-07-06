export interface CreatePlanRequest {
  exam_date: string
  daily_hours: number
  subjects: string[]
}

export interface StudyPlanResponse {
  id: string
  user_id: string
  exam_date: string
  daily_hours: number
  subjects: string[]
  status: string
  created_at: string
  updated_at: string
}

export interface PlannedDayResponse {
  plan_date: string
  day_type: string
  subject: string | null
  hours: number
}

export interface WeeklyMilestoneResponse {
  week_number: number
  week_start: string
  week_end: string
  subjects: string[]
  revision_day: string | null
  mock_test_day: string | null
  total_study_hours: number
}

export interface MonthlyMilestoneResponse {
  month_start: string
  subjects: string[]
  total_study_hours: number
}

export interface ScheduleResponse {
  daily_schedule: PlannedDayResponse[]
  weekly_milestones: WeeklyMilestoneResponse[]
  monthly_milestones: MonthlyMilestoneResponse[]
}

export interface SavedStudyPlanResponse {
  plan: StudyPlanResponse
  schedule: ScheduleResponse
}
