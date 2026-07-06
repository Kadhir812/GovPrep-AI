interface PlanActionsProps {
  status: string
  onApprove: () => void
  onReject: () => void
  onRegenerate: () => void
  onDelete: () => void
  approvePending: boolean
  rejectPending: boolean
  regeneratePending: boolean
  deletePending: boolean
}

export function PlanActions({
  status,
  onApprove,
  onReject,
  onRegenerate,
  onDelete,
  approvePending,
  rejectPending,
  regeneratePending,
  deletePending,
}: PlanActionsProps) {
  const canApproveOrReject = status === 'draft'
  const canRegenerate = status === 'draft' || status === 'rejected'

  function handleDelete() {
    if (
      window.confirm(
        'Delete this plan? This also permanently erases all of your study progress and recall history. This cannot be undone.',
      )
    ) {
      onDelete()
    }
  }

  return (
    <div className="flex flex-wrap gap-3">
      {canApproveOrReject && (
        <button
          type="button"
          onClick={onApprove}
          disabled={approvePending}
          className="rounded bg-green-600 px-4 py-2 text-sm text-white transition hover:bg-green-700 disabled:opacity-50"
        >
          {approvePending ? 'Approving…' : 'Approve plan'}
        </button>
      )}
      {canApproveOrReject && (
        <button
          type="button"
          onClick={onReject}
          disabled={rejectPending}
          className="rounded bg-red-600 px-4 py-2 text-sm text-white transition hover:bg-red-700 disabled:opacity-50"
        >
          {rejectPending ? 'Rejecting…' : 'Reject plan'}
        </button>
      )}
      {canRegenerate && (
        <button
          type="button"
          onClick={onRegenerate}
          disabled={regeneratePending}
          className="rounded bg-gray-700 px-4 py-2 text-sm text-white transition hover:bg-gray-800 disabled:opacity-50"
        >
          {regeneratePending ? 'Regenerating…' : 'Regenerate plan'}
        </button>
      )}
      <button
        type="button"
        onClick={handleDelete}
        disabled={deletePending}
        className="rounded border border-red-600 px-4 py-2 text-sm text-red-600 transition hover:bg-red-50 disabled:opacity-50"
      >
        {deletePending ? 'Deleting…' : 'Delete plan'}
      </button>
    </div>
  )
}
