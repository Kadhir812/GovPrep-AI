import { isDueToday, isOverdue } from '../../lib/recallDate'

interface RecallStatusBadgeProps {
  nextRevision: string | null
}

export function RecallStatusBadge({ nextRevision }: RecallStatusBadgeProps) {
  if (!nextRevision) {
    return (
      <span className="inline-block rounded-full bg-gray-100 px-2.5 py-0.5 text-xs font-medium text-gray-600 dark:bg-gray-700 dark:text-gray-300">
        Not scheduled
      </span>
    )
  }
  if (isOverdue(nextRevision)) {
    return (
      <span className="inline-block rounded-full bg-red-100 px-2.5 py-0.5 text-xs font-medium text-red-800">
        Overdue
      </span>
    )
  }
  if (isDueToday(nextRevision)) {
    return (
      <span className="inline-block rounded-full bg-amber-100 px-2.5 py-0.5 text-xs font-medium text-amber-800">
        Due today
      </span>
    )
  }
  return (
    <span className="inline-block rounded-full bg-blue-100 px-2.5 py-0.5 text-xs font-medium text-blue-800">
      Upcoming
    </span>
  )
}
