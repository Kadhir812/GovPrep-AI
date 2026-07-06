import { useCurrentUser } from '../../hooks/useAuth'

export function ProfileCard() {
  const { data: user, isLoading, isError } = useCurrentUser()

  return (
    <div className="rounded-lg bg-white p-6 shadow-sm dark:bg-gray-800">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase dark:text-gray-400">Profile</h2>

      {isLoading && <p className="mt-3 text-sm text-gray-500 dark:text-gray-400">Loading…</p>}
      {isError && <p className="mt-3 text-sm text-red-600">Couldn't load your profile.</p>}

      {user && (
        <dl className="mt-4 space-y-2 text-sm">
          <div className="flex justify-between">
            <dt className="text-gray-500 dark:text-gray-400">Email</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">{user.email}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500 dark:text-gray-400">Role</dt>
            <dd className="font-medium text-gray-900 capitalize dark:text-gray-100">{user.role}</dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500 dark:text-gray-400">Status</dt>
            <dd className={`font-medium ${user.is_active ? 'text-green-600' : 'text-red-600'}`}>
              {user.is_active ? 'Active' : 'Inactive'}
            </dd>
          </div>
          <div className="flex justify-between">
            <dt className="text-gray-500 dark:text-gray-400">Member since</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">
              {new Date(user.created_at).toLocaleDateString()}
            </dd>
          </div>
        </dl>
      )}
    </div>
  )
}
