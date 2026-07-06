import { useCurrentUser, useLogout } from '../../hooks/useAuth'

export function AccountCard() {
  const { data: user } = useCurrentUser()
  const logout = useLogout()

  return (
    <div className="rounded-lg bg-white p-6 shadow-sm dark:bg-gray-800">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase dark:text-gray-400">Account</h2>
      {user && <p className="mt-3 text-sm text-gray-500 dark:text-gray-400">User ID: {user.id}</p>}
      <button
        type="button"
        onClick={() => logout.mutate()}
        disabled={logout.isPending}
        className="mt-3 rounded bg-red-600 px-4 py-2 text-sm text-white transition hover:bg-red-700 disabled:opacity-50"
      >
        {logout.isPending ? 'Logging out…' : 'Log out'}
      </button>
    </div>
  )
}
