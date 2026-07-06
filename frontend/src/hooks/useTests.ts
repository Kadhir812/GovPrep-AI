import { useMutation, useQuery } from '@tanstack/react-query'
import { testsService } from '../services/testsService'
import type { CreateTestRequest, SubmitTestRequest } from '../types/tests'

export function useCreateTest() {
  return useMutation({
    mutationFn: (request: CreateTestRequest) => testsService.create(request),
  })
}

export function useSubmitTest() {
  return useMutation({
    mutationFn: ({ testId, request }: { testId: string; request: SubmitTestRequest }) =>
      testsService.submit(testId, request),
  })
}

export function useTestResult(attemptId: string | null) {
  return useQuery({
    queryKey: ['tests', 'result', attemptId],
    queryFn: () => testsService.getResult(attemptId as string),
    enabled: attemptId !== null,
  })
}

export function useTestAnalytics(attemptId: string | null) {
  return useQuery({
    queryKey: ['tests', 'analytics', attemptId],
    queryFn: () => testsService.getAnalytics(attemptId as string),
    enabled: attemptId !== null,
  })
}

export function useSyncTestProgress() {
  return useMutation({
    mutationFn: ({ attemptId, chapter }: { attemptId: string; chapter: string }) =>
      testsService.syncProgress(attemptId, { chapter }),
  })
}
