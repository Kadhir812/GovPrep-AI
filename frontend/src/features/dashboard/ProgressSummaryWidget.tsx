import { useQuery } from '@tanstack/react-query'
import { progressService } from '../../services/progressService'
import { WidgetCard } from './WidgetCard'

export function ProgressSummaryWidget() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['progress', 'analytics'],
    queryFn: () => progressService.getAnalytics(),
  })

  return (
    <WidgetCard title="Progress Summary">
      {isLoading && <p className="text-sm text-gray-500">Loading…</p>}
      {isError && <p className="text-sm text-red-600">Couldn't load progress.</p>}

      {data && (
        <div className="space-y-4">
          <div>
            <div className="flex justify-between text-sm text-gray-600">
              <span>Overall completion</span>
              <span>{Math.round(data.overall_completion * 100)}%</span>
            </div>
            <div className="mt-1 h-2 rounded-full bg-gray-100">
              <div
                className="h-2 rounded-full bg-blue-600"
                style={{ width: `${Math.round(data.overall_completion * 100)}%` }}
              />
            </div>
          </div>

          <div className="flex justify-between text-sm text-gray-600">
            <span>Average score</span>
            <span>{data.average_score === null ? 'Not scored yet' : `${Math.round(data.average_score * 100)}%`}</span>
          </div>

          <div className="flex justify-between text-sm text-gray-600">
            <span>Study hours</span>
            <span>{data.study_hours.toFixed(1)}h</span>
          </div>

          <div className="grid grid-cols-2 gap-2 text-sm">
            <div>
              <p className="text-gray-500">Strong topics</p>
              <p className="font-medium text-gray-900">{data.strong_topics.length}</p>
            </div>
            <div>
              <p className="text-gray-500">Weak topics</p>
              <p className="font-medium text-gray-900">{data.weak_topics.length}</p>
            </div>
          </div>
        </div>
      )}
    </WidgetCard>
  )
}
