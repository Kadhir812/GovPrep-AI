import { useQuery } from '@tanstack/react-query'
import { progressService } from '../../services/progressService'
import { WidgetCard } from './WidgetCard'
import { WidgetUnavailable } from './WidgetUnavailable'

const RECENT_ACTIVITY_LIMIT = 5

export function RecentActivityWidget() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['progress', 'snapshot'],
    queryFn: () => progressService.get(),
  })

  const recentTopics = (data?.topics ?? [])
    .filter((topic) => topic.last_studied !== null)
    .sort((a, b) => new Date(b.last_studied as string).getTime() - new Date(a.last_studied as string).getTime())
    .slice(0, RECENT_ACTIVITY_LIMIT)

  return (
    <WidgetCard title="Recent Activity">
      {isLoading && <p className="text-sm text-gray-500">Loading…</p>}
      {isError && <p className="text-sm text-red-600">Couldn't load activity.</p>}

      {data && recentTopics.length === 0 && <WidgetUnavailable reason="No study activity recorded yet." />}

      {recentTopics.length > 0 && (
        <ul className="space-y-2">
          {recentTopics.map((topic) => (
            <li key={topic.id} className="flex justify-between text-sm">
              <span className="text-gray-800">{topic.topic_id}</span>
              <span className="text-gray-500">{new Date(topic.last_studied as string).toLocaleDateString()}</span>
            </li>
          ))}
        </ul>
      )}
    </WidgetCard>
  )
}
