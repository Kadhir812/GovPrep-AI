import { useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { CreatePlanForm } from '../features/planner/CreatePlanForm'
import { DailyTasksTable } from '../features/planner/DailyTasksTable'
import { PlanActions } from '../features/planner/PlanActions'
import { PlanStatusBadge } from '../features/planner/PlanStatusBadge'
import {
  useApprovePlan,
  useCreatePlan,
  useDeletePlan,
  usePlan,
  useRegeneratePlan,
  useRejectPlan,
} from '../hooks/usePlanner'
import { plannerStorage } from '../lib/plannerStorage'
import type { ScheduleResponse } from '../types/plans'

export function PlannerPage() {
  const [planId, setPlanId] = useState<string | null>(() => plannerStorage.getPlanId())
  const [schedule, setSchedule] = useState<ScheduleResponse | null>(() => plannerStorage.getSchedule())

  const queryClient = useQueryClient()
  const planQuery = usePlan(planId)
  const createPlan = useCreatePlan()
  const approvePlan = useApprovePlan()
  const rejectPlan = useRejectPlan()
  const regeneratePlan = useRegeneratePlan()
  const deletePlan = useDeletePlan()

  // A cached plan_id that the backend no longer knows about (e.g. a reset
  // dev database) falls back to the create form rather than getting stuck.
  useEffect(() => {
    if (planId && planQuery.isError) {
      plannerStorage.clear()
      setPlanId(null)
      setSchedule(null)
    }
  }, [planId, planQuery.isError])

  if (!planId) {
    return (
      <CreatePlanForm
        isPending={createPlan.isPending}
        isError={createPlan.isError}
        onSubmit={(request) =>
          createPlan.mutate(request, {
            onSuccess: (saved) => {
              plannerStorage.setPlanId(saved.plan.id)
              plannerStorage.setSchedule(saved.schedule)
              queryClient.setQueryData(['plans', saved.plan.id], saved.plan)
              setPlanId(saved.plan.id)
              setSchedule(saved.schedule)
            },
          })
        }
      />
    )
  }

  if (planQuery.isLoading) {
    return <p className="text-sm text-gray-500">Loading your plan…</p>
  }

  const plan = planQuery.data
  if (!plan) {
    // planQuery.isError is handled by the effect above, which clears planId
    // and re-renders into the create form.
    return null
  }

  // Shared by regenerate and delete: both leave no current plan for this
  // view to show, so both land the user back on the setup form to choose
  // again rather than staying on (or trying to re-render) a plan detail
  // view that no longer reflects anything meaningful.
  function resetToSetupForm() {
    plannerStorage.clear()
    queryClient.removeQueries({ queryKey: ['plans', planId] })
    setPlanId(null)
    setSchedule(null)
  }

  return (
    <div className="space-y-6">
      <div className="rounded-lg bg-white p-6 shadow-sm">
        <div className="flex items-center justify-between">
          <h1 className="text-lg font-semibold text-gray-900">Your study plan</h1>
          <PlanStatusBadge status={plan.status} />
        </div>

        <dl className="mt-4 grid grid-cols-2 gap-4 text-sm sm:grid-cols-3">
          <div>
            <dt className="text-gray-500">Exam date</dt>
            <dd className="font-medium text-gray-900">{plan.exam_date}</dd>
          </div>
          <div>
            <dt className="text-gray-500">Daily hours</dt>
            <dd className="font-medium text-gray-900">{plan.daily_hours}</dd>
          </div>
          <div>
            <dt className="text-gray-500">Subjects</dt>
            <dd className="font-medium text-gray-900">{plan.subjects.join(', ')}</dd>
          </div>
        </dl>

        <div className="mt-6">
          <PlanActions
            status={plan.status}
            approvePending={approvePlan.isPending}
            rejectPending={rejectPlan.isPending}
            regeneratePending={regeneratePlan.isPending}
            deletePending={deletePlan.isPending}
            onApprove={() =>
              approvePlan.mutate(planId, {
                onSuccess: (updated) => queryClient.setQueryData(['plans', planId], updated),
              })
            }
            onReject={() =>
              rejectPlan.mutate(planId, {
                onSuccess: (updated) => queryClient.setQueryData(['plans', planId], updated),
              })
            }
            onRegenerate={() => regeneratePlan.mutate(planId, { onSuccess: resetToSetupForm })}
            onDelete={() => deletePlan.mutate(planId, { onSuccess: resetToSetupForm })}
          />
        </div>

        {(approvePlan.isError || rejectPlan.isError || regeneratePlan.isError || deletePlan.isError) && (
          <p className="mt-3 text-sm text-red-600">That action couldn't be completed. Please try again.</p>
        )}
      </div>

      <div className="rounded-lg bg-white p-6 shadow-sm">
        <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Daily tasks</h2>
        <div className="mt-3">
          {schedule ? (
            <DailyTasksTable days={schedule.daily_schedule} />
          ) : (
            <p className="text-sm text-gray-500 italic">
              Daily task breakdown isn't available after a reload — the plan-lookup API only returns plan
              status, not the schedule.
            </p>
          )}
        </div>
      </div>
    </div>
  )
}
