import { apiClient } from '../lib/axios'
import type { StudySubjectsResponse } from '../types/study'

export const studyService = {
  /** Distinct subjects present in the ingested corpus - options for the
   * Study page's subject selector. Study queries themselves go through the
   * orchestrator (see hooks/useStudy.ts), not this service. */
  async getSubjects(): Promise<StudySubjectsResponse> {
    const { data } = await apiClient.get<StudySubjectsResponse>('/study/subjects')
    return data
  },
}
