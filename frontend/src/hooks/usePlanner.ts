import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { plansService } from '../services/plansService'
import type { CreatePlanRequest } from '../types/plans'

export function usePlan(planId: string | null) {
  return useQuery({
    queryKey: ['plans', planId],
    queryFn: () => plansService.get(planId as string),
    enabled: planId !== null,
    retry: false,
  })
}

export function useCreatePlan() {
  return useMutation({
    mutationFn: (request: CreatePlanRequest) => plansService.create(request),
  })
}

/** PlannerPage also seeds `['plans', planId]` directly from this mutation's
 * result via `setQueryData` for an instant update; this invalidation is
 * the broader "reconcile with the server, and catch any other 'plans'
 * query" pass on top of that. */
export function useApprovePlan() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (planId: string) => plansService.approve(planId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['plans'] })
    },
  })
}

export function useRejectPlan() {
  return useMutation({
    mutationFn: (planId: string) => plansService.reject(planId),
  })
}

export function useRegeneratePlan() {
  return useMutation({
    mutationFn: (planId: string) => plansService.regenerate(planId),
  })
}

export function useDeletePlan() {
  return useMutation({
    mutationFn: (planId: string) => plansService.remove(planId),
  })
}
