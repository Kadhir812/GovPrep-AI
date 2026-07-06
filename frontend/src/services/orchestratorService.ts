import { apiClient } from '../lib/axios'
import type { OrchestratorQueryRequest, OrchestratorQueryResponse } from '../types/orchestrator'

export const orchestratorService = {
  async query(request: OrchestratorQueryRequest): Promise<OrchestratorQueryResponse> {
    const { data } = await apiClient.post<OrchestratorQueryResponse>('/orchestrator/query', request)
    return data
  },
}
