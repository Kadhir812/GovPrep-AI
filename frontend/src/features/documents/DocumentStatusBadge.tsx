import { DocumentStatus } from '../../types/documents'
import type { DocumentStatus as DocumentStatusType } from '../../types/documents'

const STATUS_STYLES: Record<DocumentStatusType, string> = {
  [DocumentStatus.Pending]: 'bg-gray-100 text-gray-700 dark:bg-gray-700 dark:text-gray-300',
  [DocumentStatus.Processing]: 'bg-blue-100 text-blue-800 dark:bg-blue-900 dark:text-blue-200',
  [DocumentStatus.Completed]: 'bg-green-100 text-green-800 dark:bg-green-900 dark:text-green-200',
  [DocumentStatus.Failed]: 'bg-red-100 text-red-800 dark:bg-red-900 dark:text-red-200',
}

interface DocumentStatusBadgeProps {
  status: DocumentStatusType
}

export function DocumentStatusBadge({ status }: DocumentStatusBadgeProps) {
  return (
    <span
      className={`inline-block rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${STATUS_STYLES[status]}`}
    >
      {status}
    </span>
  )
}
