import { apiClient } from '../lib/axios'
import type { CreatePlanRequest, SavedStudyPlanResponse, StudyPlanResponse } from '../types/plans'

export const plansService = {
  async create(request: CreatePlanRequest): Promise<SavedStudyPlanResponse> {
    const { data } = await apiClient.post<SavedStudyPlanResponse>('/plans', request)
    return data
  },

  async get(planId: string): Promise<StudyPlanResponse> {
    const { data } = await apiClient.get<StudyPlanResponse>(`/plans/${planId}`)
    return data
  },

  async approve(planId: string): Promise<StudyPlanResponse> {
    const { data } = await apiClient.post<StudyPlanResponse>(`/plans/${planId}/approve`)
    return data
  },

  async reject(planId: string): Promise<StudyPlanResponse> {
    const { data } = await apiClient.post<StudyPlanResponse>(`/plans/${planId}/reject`)
    return data
  },

  async regenerate(planId: string): Promise<SavedStudyPlanResponse> {
    const { data } = await apiClient.post<SavedStudyPlanResponse>(`/plans/${planId}/regenerate`)
    return data
  },

  async remove(planId: string): Promise<void> {
    await apiClient.delete(`/plans/${planId}`)
  },
}
