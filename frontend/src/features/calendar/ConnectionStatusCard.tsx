import type { GoogleCalendarStatusResponse } from '../../types/googleCalendar'

interface ConnectionStatusCardProps {
  status: GoogleCalendarStatusResponse | undefined
  isLoading: boolean
  isError: boolean
  onConnect: () => void
  onDisconnect: () => void
  connectPending: boolean
  disconnectPending: boolean
}

export function ConnectionStatusCard({
  status,
  isLoading,
  isError,
  onConnect,
  onDisconnect,
  connectPending,
  disconnectPending,
}: ConnectionStatusCardProps) {
  return (
    <div className="rounded-lg bg-white p-6 shadow-sm dark:bg-gray-800">
      <div className="flex items-center justify-between">
        <h1 className="text-lg font-semibold text-gray-900 dark:text-gray-100">Google Calendar</h1>
        {status && (
          <span
            className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium ${
              status.connected
                ? 'bg-green-100 text-green-800'
                : 'bg-gray-100 text-gray-600 dark:bg-gray-700 dark:text-gray-300'
            }`}
          >
            {status.connected ? 'Connected' : 'Not connected'}
          </span>
        )}
      </div>

      {isLoading && <p className="mt-3 text-sm text-gray-500 dark:text-gray-400">Checking connection…</p>}
      {isError && <p className="mt-3 text-sm text-red-600">Couldn't check connection status.</p>}

      {status?.connected && (
        <dl className="mt-4 space-y-1 text-sm">
          {status.scope && (
            <div className="flex justify-between">
              <dt className="text-gray-500 dark:text-gray-400">Scope</dt>
              <dd className="text-gray-800 dark:text-gray-200">{status.scope}</dd>
            </div>
          )}
          {status.expires_at && (
            <div className="flex justify-between">
              <dt className="text-gray-500 dark:text-gray-400">Token expires</dt>
              <dd className="text-gray-800 dark:text-gray-200">{new Date(status.expires_at).toLocaleString()}</dd>
            </div>
          )}
        </dl>
      )}

      <div className="mt-4">
        {status?.connected ? (
          <button
            type="button"
            onClick={onDisconnect}
            disabled={disconnectPending}
            className="rounded bg-red-600 px-4 py-2 text-sm text-white transition hover:bg-red-700 disabled:opacity-50"
          >
            {disconnectPending ? 'Disconnecting…' : 'Disconnect'}
          </button>
        ) : (
          <button
            type="button"
            onClick={onConnect}
            disabled={connectPending}
            className="rounded bg-blue-600 px-4 py-2 text-sm text-white transition hover:bg-blue-700 disabled:opacity-50"
          >
            {connectPending ? 'Redirecting…' : 'Connect Google Calendar'}
          </button>
        )}
      </div>
    </div>
  )
}
