import { useMutation } from '@tanstack/react-query'
import { orchestratorService } from '../services/orchestratorService'
import type { StudyCitationResponse, StudyQueryRequest, StudyQueryResponse } from '../types/study'

/** Shape of the Study Graph's `StudyAgentResponse` dataclass as
 * `jsonable_encoder` serializes it through `/orchestrator/query` - unlike
 * `/study/query`'s own handler, the orchestrator route does no per-agent
 * reshaping, so `confidence_score` isn't renamed to `confidence` and the
 * unused `retrieved_chunks` field isn't dropped. */
interface OrchestratorStudyResult {
  answer: string
  citations: StudyCitationResponse[]
  related_topics: string[]
  confidence_score: number
}

async function queryStudyAgent(question: string): Promise<StudyQueryResponse> {
  const { response } = await orchestratorService.query({ intent: 'study', query: question })
  const result = response as OrchestratorStudyResult
  return {
    answer: result.answer,
    citations: result.citations,
    related_topics: result.related_topics,
    confidence: result.confidence_score,
  }
}

export function useStudyQuery() {
  return useMutation({
    mutationFn: (request: StudyQueryRequest) => queryStudyAgent(request.question),
  })
}
