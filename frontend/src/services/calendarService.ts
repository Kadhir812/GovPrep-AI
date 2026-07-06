import { apiClient } from '../lib/axios'
import type { SyncPlanResponse } from '../types/calendar'
import type { RevisionEvent } from '../types/calendarEvents'
import type { AuthorizationUrlResponse } from '../types/googleCalendar'
import type { GenerateRecallRequest } from '../types/recall'

export const calendarService = {
  async connect(): Promise<AuthorizationUrlResponse> {
    const { data } = await apiClient.post<AuthorizationUrlResponse>('/calendar/connect')
    return data
  },

  async disconnect(): Promise<void> {
    await apiClient.delete('/calendar/disconnect')
  },

  async syncPlan(planId: string): Promise<SyncPlanResponse> {
    const { data } = await apiClient.post<SyncPlanResponse>(`/calendar/sync/plan/${planId}`)
    return data
  },

  async syncRecall(request: GenerateRecallRequest): Promise<RevisionEvent> {
    const { data } = await apiClient.post<RevisionEvent>('/calendar/sync/recall', request)
    return data
  },
}
