import { useQueryClient } from '@tanstack/react-query'
import { ConnectionStatusCard } from '../features/calendar/ConnectionStatusCard'
import { SyncPlannerCard } from '../features/calendar/SyncPlannerCard'
import { SyncRecallCard } from '../features/calendar/SyncRecallCard'
import {
  useConnectCalendar,
  useDisconnectCalendar,
  useGoogleCalendarStatus,
  useSyncPlan,
  useSyncRecall,
} from '../hooks/useCalendar'
import { usePlan } from '../hooks/usePlanner'
import { plannerStorage } from '../lib/plannerStorage'

export function CalendarPage() {
  const queryClient = useQueryClient()
  const statusQuery = useGoogleCalendarStatus()
  const connectCalendar = useConnectCalendar()
  const disconnectCalendar = useDisconnectCalendar()
  const syncPlan = useSyncPlan()
  const syncRecall = useSyncRecall()

  const planId = plannerStorage.getPlanId()
  const planQuery = usePlan(planId)
  const connected = statusQuery.data?.connected ?? false

  function handleConnect() {
    connectCalendar.mutate(undefined, {
      onSuccess: (result) => {
        // Opened in a new tab so the SPA stays mounted; TanStack Query's
        // refetchOnWindowFocus picks up the new connection status as soon
        // as the user switches back to this tab after completing consent.
        window.open(result.authorization_url, '_blank', 'noopener,noreferrer')
      },
    })
  }

  function handleSyncPlan() {
    if (!planId) return
    syncPlan.mutate(planId, {
      onSuccess: (synced) => {
        // Sync approves the plan as a side effect - keep the cached plan
        // query in sync so SyncPlannerCard immediately reflects the new
        // (non-draft) status instead of only updating after a reload.
        queryClient.setQueryData(['plans', planId], synced.plan)
      },
    })
  }

  return (
    <div className="space-y-6">
      <ConnectionStatusCard
        status={statusQuery.data}
        isLoading={statusQuery.isLoading}
        isError={statusQuery.isError}
        onConnect={handleConnect}
        onDisconnect={() => disconnectCalendar.mutate()}
        connectPending={connectCalendar.isPending}
        disconnectPending={disconnectCalendar.isPending}
      />

      <SyncPlannerCard
        planId={planId}
        planStatus={planQuery.data?.status}
        isPlanLoading={planQuery.isLoading}
        onSync={handleSyncPlan}
        isPending={syncPlan.isPending}
        error={syncPlan.error}
        result={syncPlan.data}
        connected={connected}
      />

      <SyncRecallCard
        onSync={(topicId) => syncRecall.mutate(topicId)}
        isPending={syncRecall.isPending}
        error={syncRecall.error}
        result={syncRecall.data}
        connected={connected}
      />
    </div>
  )
}
