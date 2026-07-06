import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { progressService } from '../services/progressService'
import type { UpdateScoreRequest, UpdateStudyRequest } from '../types/progress'

export function useProgressAnalytics() {
  return useQuery({
    queryKey: ['progress', 'analytics'],
    queryFn: () => progressService.getAnalytics(),
  })
}

export function useProgressSnapshot() {
  return useQuery({
    queryKey: ['progress', 'snapshot'],
    queryFn: () => progressService.get(),
  })
}

/** Records a completed study task. Invalidates every `['progress', ...]`
 * query - both the Progress page's own queries and the Dashboard's
 * ProgressSummaryWidget/RecentActivityWidget, which key their `useQuery`
 * calls under the same `'progress'` namespace. Also invalidates
 * `['recall']`: a newly-recorded topic can change the topic list
 * TodaysRecallWidget/RecallPage derive their schedules from (both compose
 * `progressService.get()` themselves rather than reading this cache, so
 * they'd otherwise stay stale). */
export function useRecordStudy() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: UpdateStudyRequest) => progressService.updateStudy(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['progress'] })
      queryClient.invalidateQueries({ queryKey: ['recall'] })
    },
  })
}

/** Same invalidation posture as `useRecordStudy` - the Test result screen
 * calls this after a successful evaluation to sync the topic's score. */
export function useUpdateScore() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: UpdateScoreRequest) => progressService.updateScore(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['progress'] })
    },
  })
}
