import { useCurrentUser, useLogout } from '../../hooks/useAuth'

interface TopbarProps {
  onMenuClick: () => void
}

export function Topbar({ onMenuClick }: TopbarProps) {
  const { data: user } = useCurrentUser()
  const logout = useLogout()

  return (
    <header className="flex h-16 items-center justify-between border-b border-gray-200 bg-white px-4 dark:border-gray-700 dark:bg-gray-800">
      <button
        type="button"
        onClick={onMenuClick}
        className="rounded p-1 text-gray-600 hover:bg-gray-100 md:hidden dark:text-gray-300 dark:hover:bg-gray-700"
        aria-label="Open menu"
      >
        ☰
      </button>

      <div className="ml-auto flex items-center gap-4">
        {user && <span className="text-sm text-gray-600 dark:text-gray-300">{user.email}</span>}
        <button
          type="button"
          onClick={() => logout.mutate()}
          disabled={logout.isPending}
          className="rounded bg-gray-800 px-3 py-1.5 text-sm text-white transition hover:bg-gray-900 disabled:opacity-50"
        >
          {logout.isPending ? 'Logging out…' : 'Log out'}
        </button>
      </div>
    </header>
  )
}
