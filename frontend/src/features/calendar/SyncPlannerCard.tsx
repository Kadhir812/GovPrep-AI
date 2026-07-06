import { getApiErrorMessage } from '../../lib/errorMessage'
import type { SyncPlanResponse } from '../../types/calendar'
import { CalendarEventItem } from './CalendarEventItem'

interface SyncPlannerCardProps {
  planId: string | null
  planStatus: string | undefined
  isPlanLoading: boolean
  onSync: () => void
  isPending: boolean
  error: unknown
  result: SyncPlanResponse | undefined
  connected: boolean
}

export function SyncPlannerCard({
  planId,
  planStatus,
  isPlanLoading,
  onSync,
  isPending,
  error,
  result,
  connected,
}: SyncPlannerCardProps) {
  // A draft plan gets approved-and-synced; an already-active plan (e.g.
  // approved directly on the Plans page) is synced in place, no re-approval
  // needed. Only a rejected plan genuinely can't be synced without first
  // being regenerated back to draft.
  const canSync = planStatus === 'draft' || planStatus === 'active'

  return (
    <div className="rounded-lg bg-white p-6 shadow-sm">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Sync Planner</h2>

      {!planId ? (
        <p className="mt-3 text-sm text-gray-500 italic">
          No plan to sync yet — create one on the Plans page first.
        </p>
      ) : (
        <>
          <p className="mt-3 text-sm text-gray-600">
            Creates a calendar event for every task in your current study plan.
          </p>

          {!connected && <p className="mt-2 text-sm text-amber-600">Connect Google Calendar first.</p>}

          {isPlanLoading && <p className="mt-2 text-sm text-gray-500">Checking plan status…</p>}

          {!isPlanLoading && planStatus === 'rejected' && (
            <p className="mt-2 text-sm text-amber-600">
              This plan was rejected — regenerate it on the Plans page before syncing.
            </p>
          )}

          {Boolean(error) && (
            <p className="mt-2 text-sm text-red-600">
              {getApiErrorMessage(error, "Couldn't sync the plan. Please try again.")}
            </p>
          )}

          {canSync && (
            <button
              type="button"
              onClick={onSync}
              disabled={isPending || !connected}
              className="mt-3 rounded bg-blue-600 px-4 py-2 text-sm text-white transition hover:bg-blue-700 disabled:opacity-50"
            >
              {isPending ? 'Syncing…' : 'Sync plan to calendar'}
            </button>
          )}

          {result && (
            <div className="mt-4 space-y-2">
              <p className="text-sm text-gray-600">
                {result.created_events.length} event{result.created_events.length === 1 ? '' : 's'} created
                {result.failed_task_count > 0 && (
                  <span className="text-amber-600"> · {result.failed_task_count} task(s) failed to sync</span>
                )}
              </p>
              {result.created_events.length > 0 && (
                <ul className="max-h-64 space-y-1 overflow-y-auto rounded border border-gray-200 p-2">
                  {result.created_events.map((event, index) => (
                    <CalendarEventItem key={event.id ?? index} event={event} />
                  ))}
                </ul>
              )}
            </div>
          )}
        </>
      )}
    </div>
  )
}
