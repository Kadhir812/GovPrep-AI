import type { ScheduleResponse } from '../types/plans'

const PLAN_ID_KEY = 'planner:active_plan_id'
const SCHEDULE_KEY = 'planner:active_schedule'
const COMPLETED_TASK_DATES_KEY = 'planner:completed_task_dates'

// GET /plans/{id} only returns plan status/metadata, never the schedule
// (only create/regenerate return that) - so the daily-task breakdown is
// cached here from whichever of those two calls last produced it.
export const plannerStorage = {
  getPlanId(): string | null {
    return localStorage.getItem(PLAN_ID_KEY)
  },

  setPlanId(planId: string): void {
    localStorage.setItem(PLAN_ID_KEY, planId)
  },

  getSchedule(): ScheduleResponse | null {
    const raw = localStorage.getItem(SCHEDULE_KEY)
    if (!raw) return null
    try {
      return JSON.parse(raw) as ScheduleResponse
    } catch {
      return null
    }
  },

  setSchedule(schedule: ScheduleResponse): void {
    localStorage.setItem(SCHEDULE_KEY, JSON.stringify(schedule))
  },

  // POST /progress/study has no read-back API for "which plan_date was this
  // for" (topic_progress is aggregated per topic, not per calendar day, and
  // a subject can repeat across several days) - so which daily tasks are
  // marked complete is cached here, the same client-only workaround as the
  // schedule itself.
  getCompletedTaskDates(): string[] {
    const raw = localStorage.getItem(COMPLETED_TASK_DATES_KEY)
    if (!raw) return []
    try {
      return JSON.parse(raw) as string[]
    } catch {
      return []
    }
  },

  setCompletedTaskDates(planDates: string[]): void {
    localStorage.setItem(COMPLETED_TASK_DATES_KEY, JSON.stringify(planDates))
  },

  clear(): void {
    localStorage.removeItem(PLAN_ID_KEY)
    localStorage.removeItem(SCHEDULE_KEY)
    localStorage.removeItem(COMPLETED_TASK_DATES_KEY)
  },
}
