import { ConnectionStatusCard } from '../features/calendar/ConnectionStatusCard'
import { AccountCard } from '../features/settings/AccountCard'
import { PasswordCard } from '../features/settings/PasswordCard'
import { ProfileCard } from '../features/settings/ProfileCard'
import { ThemeCard } from '../features/settings/ThemeCard'
import { useConnectCalendar, useDisconnectCalendar, useGoogleCalendarStatus } from '../hooks/useCalendar'

export function SettingsPage() {
  const statusQuery = useGoogleCalendarStatus()
  const connectCalendar = useConnectCalendar()
  const disconnectCalendar = useDisconnectCalendar()

  function handleConnect() {
    connectCalendar.mutate(undefined, {
      onSuccess: (result) => {
        window.open(result.authorization_url, '_blank', 'noopener,noreferrer')
      },
    })
  }

  return (
    <div className="space-y-6">
      <ProfileCard />
      <PasswordCard />
      <ConnectionStatusCard
        status={statusQuery.data}
        isLoading={statusQuery.isLoading}
        isError={statusQuery.isError}
        onConnect={handleConnect}
        onDisconnect={() => disconnectCalendar.mutate()}
        connectPending={connectCalendar.isPending}
        disconnectPending={disconnectCalendar.isPending}
      />
      <ThemeCard />
      <AccountCard />
    </div>
  )
}
