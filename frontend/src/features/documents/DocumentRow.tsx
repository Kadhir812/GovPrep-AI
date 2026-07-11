import { useEffect, useState } from 'react'
import { useDocumentProgress } from '../../hooks/useDocuments'
import { DocumentStatus } from '../../types/documents'
import type { DocumentResponse } from '../../types/documents'
import { DocumentStatusBadge } from './DocumentStatusBadge'

interface DocumentRowProps {
  document: DocumentResponse
  onDelete: (documentId: string) => void
  deletePending: boolean
  canReindex: boolean
  onReindex: (documentId: string) => void
  reindexPending: boolean
  reindexError: string | null
}

export function DocumentRow({
  document,
  onDelete,
  deletePending,
  canReindex,
  onReindex,
  reindexPending,
  reindexError,
}: DocumentRowProps) {
  const [showDetails, setShowDetails] = useState(false)
  // A re-index is accepted (202) before its background task has necessarily
  // flipped the document to "processing" - this keeps the progress bar/badge
  // live from the moment the click lands instead of waiting for a refetch
  // that might still show the old "completed" snapshot. Cleared once the
  // progress endpoint itself reports a non-processing status.
  const [justTriggeredReindex, setJustTriggeredReindex] = useState(false)

  const effectiveInitialStatus = justTriggeredReindex ? DocumentStatus.Processing : document.status
  const progressQuery = useDocumentProgress(document.id, effectiveInitialStatus)

  // The progress endpoint's own `status` is fresher than the list snapshot
  // while polling is active; falls back to the list snapshot otherwise.
  const displayStatus = progressQuery.data?.status ?? effectiveInitialStatus
  const showProgressBar =
    progressQuery.data && (displayStatus === DocumentStatus.Pending || displayStatus === DocumentStatus.Processing)
  const isProcessing = displayStatus === DocumentStatus.Pending || displayStatus === DocumentStatus.Processing

  useEffect(() => {
    if (justTriggeredReindex && progressQuery.data && !isProcessing) {
      setJustTriggeredReindex(false)
    }
  }, [justTriggeredReindex, progressQuery.data, isProcessing])

  function handleDelete() {
    if (window.confirm(`Delete "${document.title}"? This cannot be undone.`)) {
      onDelete(document.id)
    }
  }

  function handleReindex() {
    if (window.confirm(`Re-index "${document.title}"? This rebuilds its chunks and embeddings in place.`)) {
      setJustTriggeredReindex(true)
      onReindex(document.id)
    }
  }

  return (
    <div className="rounded-lg bg-white p-5 shadow-sm dark:bg-gray-800">
      <div className="flex items-center justify-between gap-3">
        <div className="min-w-0">
          <p className="truncate text-sm font-medium text-gray-900 dark:text-gray-100">{document.title}</p>
          <p className="truncate text-xs text-gray-500 dark:text-gray-400">{document.filename}</p>
        </div>
        <DocumentStatusBadge status={displayStatus} />
      </div>

      {displayStatus === DocumentStatus.Failed && (
        <p className="mt-2 text-xs text-red-600">Processing failed - re-upload the file to try again.</p>
      )}

      {showProgressBar && progressQuery.data && (
        <div className="mt-3">
          <div className="h-1.5 w-full overflow-hidden rounded-full bg-gray-100 dark:bg-gray-700">
            <div
              className="h-full rounded-full bg-blue-600 transition-all"
              style={{ width: `${progressQuery.data.progress_percent}%` }}
            />
          </div>
          <p className="mt-1 text-xs text-gray-500 dark:text-gray-400">
            {progressQuery.data.progress_percent}%
            {progressQuery.data.stage ? ` · ${progressQuery.data.stage}` : ''}
            {progressQuery.data.detail ? ` — ${progressQuery.data.detail}` : ''}
            {!progressQuery.data.stage && ` · ${progressQuery.data.chunk_count} chunks indexed`}
          </p>
        </div>
      )}

      <div className="mt-3 flex flex-wrap items-center gap-4 text-xs">
        <button
          type="button"
          onClick={() => setShowDetails((prev) => !prev)}
          className="font-medium text-blue-600 hover:underline dark:text-blue-400"
        >
          {showDetails ? 'Hide details' : 'View details'}
        </button>
        <button
          type="button"
          onClick={handleDelete}
          disabled={deletePending}
          className="font-medium text-red-600 hover:underline disabled:opacity-50 dark:text-red-400"
        >
          Delete
        </button>
        {canReindex && (
          <button
            type="button"
            onClick={handleReindex}
            disabled={reindexPending || isProcessing}
            title="Rebuild this book's chunks, subject metadata, table extraction, and embeddings using the latest pipeline"
            className="font-medium text-emerald-600 hover:underline disabled:opacity-50 dark:text-emerald-400"
          >
            {reindexPending || (justTriggeredReindex && isProcessing) ? 'Re-indexing…' : 'Re-index'}
          </button>
        )}
      </div>

      {canReindex && reindexError && <p className="mt-2 text-xs text-red-600">{reindexError}</p>}

      {showDetails && (
        <dl className="mt-3 grid grid-cols-2 gap-3 border-t border-gray-100 pt-3 text-xs text-gray-600 sm:grid-cols-3 dark:border-gray-700 dark:text-gray-400">
          <div>
            <dt>File type</dt>
            <dd className="font-medium text-gray-900 uppercase dark:text-gray-100">{document.file_type}</dd>
          </div>
          <div>
            <dt>Source</dt>
            <dd className="font-medium text-gray-900 capitalize dark:text-gray-100">
              {document.source.replace('_', ' ')}
            </dd>
          </div>
          <div>
            <dt>Language</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">{document.language ?? '—'}</dd>
          </div>
          <div>
            <dt>Pages</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">{document.total_pages ?? '—'}</dd>
          </div>
          <div>
            <dt>Uploaded</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">
              {new Date(document.uploaded_at).toLocaleString()}
            </dd>
          </div>
          <div>
            <dt>Updated</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">
              {new Date(document.updated_at).toLocaleString()}
            </dd>
          </div>
          <div className="col-span-2 sm:col-span-3">
            <dt>Hash</dt>
            <dd className="truncate font-mono text-[11px] text-gray-700 dark:text-gray-300">{document.hash}</dd>
          </div>
        </dl>
      )}
    </div>
  )
}
