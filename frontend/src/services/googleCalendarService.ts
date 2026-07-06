import { apiClient } from '../lib/axios'
import type { AuthorizationUrlResponse, GoogleCalendarStatusResponse } from '../types/googleCalendar'

export const googleCalendarService = {
  async authorize(): Promise<AuthorizationUrlResponse> {
    const { data } = await apiClient.get<AuthorizationUrlResponse>('/integrations/google-calendar/authorize')
    return data
  },

  async status(): Promise<GoogleCalendarStatusResponse> {
    const { data } = await apiClient.get<GoogleCalendarStatusResponse>('/integrations/google-calendar/status')
    return data
  },
}
