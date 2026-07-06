import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { calendarService } from '../services/calendarService'
import { googleCalendarService } from '../services/googleCalendarService'

export function useGoogleCalendarStatus() {
  return useQuery({
    queryKey: ['calendar', 'status'],
    queryFn: () => googleCalendarService.status(),
  })
}

export function useConnectCalendar() {
  return useMutation({
    mutationFn: () => calendarService.connect(),
  })
}

export function useDisconnectCalendar() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: () => calendarService.disconnect(),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['calendar', 'status'] })
    },
  })
}

/** `POST /calendar/sync/plan/{id}` reuses `PlannerCalendarSyncService
 * .approve_and_sync()`, which calls `ApprovalService.approve()` internally
 * - the same draft-to-active transition the Planner page's own Approve
 * button makes. Invalidating `['plans']` keeps that in sync regardless of
 * which entry point triggered the approval. */
export function useSyncPlan() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (planId: string) => calendarService.syncPlan(planId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['plans'] })
    },
  })
}

/** `POST /calendar/sync/recall` reuses `RecallCalendarSyncService
 * .generate_and_sync()`, which runs `RecallPipeline.run()` - the same
 * schedule upsert `POST /recall/generate` or completing a revision would
 * cause. Invalidates `['recall']` so TodaysRecallWidget/RecallPage (which
 * otherwise have no way to know this schedule changed) refetch. */
export function useSyncRecall() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (topicId: string) => calendarService.syncRecall({ topic_id: topicId }),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['recall'] })
    },
  })
}
