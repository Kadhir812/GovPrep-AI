import type { CalendarEvent } from './calendarEvents'
import type { StudyPlanResponse } from './plans'

export interface SyncPlanResponse {
  plan: StudyPlanResponse
  created_events: CalendarEvent[]
  failed_task_count: number
}
