import { useState } from 'react'
import { useRecordStudy } from '../../hooks/useProgress'
import { plannerStorage } from '../../lib/plannerStorage'
import type { PlannedDayResponse } from '../../types/plans'

interface DailyTasksTableProps {
  days: PlannedDayResponse[]
}

const DAY_TYPE_LABELS: Record<string, string> = {
  study: 'Study',
  revision: 'Revision',
  mock_test: 'Mock test',
}

export function DailyTasksTable({ days }: DailyTasksTableProps) {
  const [completedDates, setCompletedDates] = useState<Set<string>>(
    () => new Set(plannerStorage.getCompletedTaskDates()),
  )
  const [pendingDate, setPendingDate] = useState<string | null>(null)
  const recordStudy = useRecordStudy()

  if (days.length === 0) {
    return <p className="text-sm text-gray-500 italic">No daily tasks in this schedule.</p>
  }

  function handleComplete(day: PlannedDayResponse) {
    if (!day.subject) return
    setPendingDate(day.plan_date)
    recordStudy.mutate(
      { topic_id: day.subject, study_hours: day.hours, completed: true },
      {
        onSuccess: () =>
          setCompletedDates((prev) => {
            const next = new Set(prev).add(day.plan_date)
            plannerStorage.setCompletedTaskDates([...next])
            return next
          }),
        onSettled: () => setPendingDate(null),
      },
    )
  }

  return (
    <div className="max-h-96 overflow-y-auto rounded border border-gray-200">
      <table className="min-w-full divide-y divide-gray-200 text-sm">
        <thead className="sticky top-0 bg-gray-50">
          <tr>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Date</th>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Type</th>
            <th className="px-3 py-2 text-left font-medium text-gray-500">Subject</th>
            <th className="px-3 py-2 text-right font-medium text-gray-500">Hours</th>
            <th className="px-3 py-2 text-right font-medium text-gray-500">Status</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-gray-100">
          {days.map((day) => {
            const isStudyTask = day.day_type === 'study' && day.subject !== null
            const isCompleted = completedDates.has(day.plan_date)
            const isPending = pendingDate === day.plan_date

            return (
              <tr key={day.plan_date}>
                <td className="px-3 py-2 text-gray-800">{day.plan_date}</td>
                <td className="px-3 py-2 text-gray-600">{DAY_TYPE_LABELS[day.day_type] ?? day.day_type}</td>
                <td className="px-3 py-2 text-gray-600">{day.subject ?? '—'}</td>
                <td className="px-3 py-2 text-right text-gray-600">{day.hours}</td>
                <td className="px-3 py-2 text-right">
                  {!isStudyTask ? (
                    <span className="text-xs text-gray-400">—</span>
                  ) : isCompleted ? (
                    <span className="text-xs font-medium text-green-700">Completed</span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => handleComplete(day)}
                      disabled={isPending}
                      className="rounded bg-blue-600 px-2 py-1 text-xs text-white transition hover:bg-blue-700 disabled:opacity-50"
                    >
                      {isPending ? 'Saving…' : 'Mark complete'}
                    </button>
                  )}
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>

      {recordStudy.isError && (
        <p className="border-t border-gray-200 px-3 py-2 text-xs text-red-600">
          Couldn't save that as complete. Please try again.
        </p>
      )}
    </div>
  )
}
