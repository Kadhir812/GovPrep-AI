import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { documentsService } from '../services/documentsService'
import { DocumentStatus } from '../types/documents'
import type { DocumentStatus as DocumentStatusType } from '../types/documents'

function isProcessingStatus(status: DocumentStatusType | undefined): boolean {
  return status === DocumentStatus.Pending || status === DocumentStatus.Processing
}

export function useDocuments(params: { limit: number; offset: number }) {
  return useQuery({
    queryKey: ['documents', 'list', params.limit, params.offset],
    queryFn: () => documentsService.list(params),
  })
}

export function useUploadDocument() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (file: File) => documentsService.upload(file),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents', 'list'] })
    },
  })
}

export function useDeleteDocument() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (documentId: string) => documentsService.delete(documentId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['documents', 'list'] })
    },
  })
}

export function useReindexDocument() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (documentId: string) => documentsService.reindex(documentId),
    onSuccess: (_data, documentId) => {
      queryClient.invalidateQueries({ queryKey: ['documents', 'list'] })
      queryClient.invalidateQueries({ queryKey: ['documents', 'progress', documentId] })
    },
  })
}

/** Only polls documents that started out pending/processing, and stops once
 * the fetched status turns terminal - a document that was already
 * completed/failed when the list loaded never issues a progress request. */
export function useDocumentProgress(documentId: string, initialStatus: DocumentStatusType) {
  return useQuery({
    queryKey: ['documents', 'progress', documentId],
    queryFn: () => documentsService.getProgress(documentId),
    enabled: isProcessingStatus(initialStatus),
    refetchInterval: (query) => (isProcessingStatus(query.state.data?.status) ? 3000 : false),
  })
}
