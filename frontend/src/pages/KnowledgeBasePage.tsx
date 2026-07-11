import { useState } from 'react'
import { DocumentRow } from '../features/documents/DocumentRow'
import { UploadDocumentForm } from '../features/documents/UploadDocumentForm'
import { useCurrentUser } from '../hooks/useAuth'
import { useDeleteDocument, useDocuments, useReindexDocument, useUploadDocument } from '../hooks/useDocuments'
import { getApiErrorMessage } from '../lib/errorMessage'
import { Role } from '../types/auth'

const PAGE_SIZE = 20

export function KnowledgeBasePage() {
  const [offset, setOffset] = useState(0)
  const [formKey, setFormKey] = useState(0)

  const documentsQuery = useDocuments({ limit: PAGE_SIZE, offset })
  const uploadDocument = useUploadDocument()
  const deleteDocument = useDeleteDocument()
  const reindexDocument = useReindexDocument()
  const currentUser = useCurrentUser()
  const canReindex = currentUser.data?.role === Role.Admin

  function handleUpload(file: File) {
    uploadDocument.mutate(file, {
      onSuccess: () => {
        setOffset(0)
        setFormKey((prev) => prev + 1)
      },
    })
  }

  const documents = documentsQuery.data?.items ?? []
  const total = documentsQuery.data?.total ?? 0
  const hasPrevious = offset > 0
  const hasNext = offset + PAGE_SIZE < total

  return (
    <div className="space-y-6">
      <UploadDocumentForm
        key={formKey}
        onSubmit={handleUpload}
        isPending={uploadDocument.isPending}
        isError={uploadDocument.isError}
        errorMessage={
          uploadDocument.isError ? getApiErrorMessage(uploadDocument.error, 'Upload failed. Please try again.') : null
        }
      />

      {documentsQuery.isLoading && <p className="text-sm text-gray-500 dark:text-gray-400">Loading documents…</p>}
      {documentsQuery.isError && <p className="text-sm text-red-600">Couldn't load documents.</p>}

      {documentsQuery.data && documents.length === 0 && (
        <p className="text-sm text-gray-500 italic dark:text-gray-400">No documents uploaded yet.</p>
      )}

      {documents.length > 0 && (
        <div className="space-y-4">
          {documents.map((document) => (
            <DocumentRow
              key={document.id}
              document={document}
              onDelete={(documentId) => deleteDocument.mutate(documentId)}
              deletePending={deleteDocument.isPending}
              canReindex={canReindex}
              onReindex={(documentId) => reindexDocument.mutate(documentId)}
              reindexPending={reindexDocument.isPending && reindexDocument.variables === document.id}
              reindexError={
                reindexDocument.isError && reindexDocument.variables === document.id
                  ? getApiErrorMessage(reindexDocument.error, 'Re-index failed. Please try again.')
                  : null
              }
            />
          ))}
        </div>
      )}

      {deleteDocument.isError && (
        <p className="text-sm text-red-600">
          {getApiErrorMessage(deleteDocument.error, "Couldn't delete the document. Please try again.")}
        </p>
      )}

      {total > PAGE_SIZE && (
        <div className="flex items-center justify-between text-sm">
          <button
            type="button"
            onClick={() => setOffset((prev) => Math.max(0, prev - PAGE_SIZE))}
            disabled={!hasPrevious}
            className="rounded bg-gray-100 px-3 py-1.5 text-gray-700 disabled:opacity-50 dark:bg-gray-800 dark:text-gray-300"
          >
            Previous
          </button>
          <span className="text-gray-500 dark:text-gray-400">
            {offset + 1}–{Math.min(offset + PAGE_SIZE, total)} of {total}
          </span>
          <button
            type="button"
            onClick={() => setOffset((prev) => prev + PAGE_SIZE)}
            disabled={!hasNext}
            className="rounded bg-gray-100 px-3 py-1.5 text-gray-700 disabled:opacity-50 dark:bg-gray-800 dark:text-gray-300"
          >
            Next
          </button>
        </div>
      )}
    </div>
  )
}
