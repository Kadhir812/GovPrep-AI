import { useMutation, useQuery } from '@tanstack/react-query'
import { orchestratorService } from '../services/orchestratorService'
import { studyService } from '../services/studyService'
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

async function queryStudyAgent(request: StudyQueryRequest): Promise<StudyQueryResponse> {
  // `metadata.document_ids`/`metadata.subjects` are the graph-side
  // equivalents of the plain /study/query route's own fields - the study
  // graph node reads them off GraphState["metadata"] (see backend
  // graphs/study_graph.py).
  const metadata: Record<string, unknown> = {}
  if (request.document_ids?.length) metadata.document_ids = request.document_ids
  if (request.subjects?.length) metadata.subjects = request.subjects
  const { response } = await orchestratorService.query({ intent: 'study', query: request.question, metadata })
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
    mutationFn: (request: StudyQueryRequest) => queryStudyAgent(request),
  })
}

export function useSubjects() {
  return useQuery({
    queryKey: ['study', 'subjects'],
    queryFn: () => studyService.getSubjects(),
  })
}
