import { useQuery } from '@tanstack/react-query'
import { progressService } from '../../services/progressService'
import { recallService } from '../../services/recallService'
import type { RecallSchedule } from '../../types/recall'
import { WidgetCard } from './WidgetCard'
import { WidgetUnavailable } from './WidgetUnavailable'

function isDueToday(schedule: RecallSchedule): boolean {
  const today = new Date().toISOString().slice(0, 10)
  return schedule.next_revision <= today
}

async function fetchSchedulesDueToday(): Promise<RecallSchedule[]> {
  // No endpoint lists a user's recall schedules directly - GET /recall/schedule
  // takes one topic_id at a time. Composed from the topic_ids the Progress
  // API already gives us, so this still only calls existing endpoints.
  const snapshot = await progressService.get()
  const results = await Promise.allSettled(
    snapshot.topics.map((topic) => recallService.getSchedule(topic.topic_id)),
  )
  return results
    .filter((result): result is PromiseFulfilledResult<RecallSchedule> => result.status === 'fulfilled')
    .map((result) => result.value)
    .filter(isDueToday)
}

export function TodaysRecallWidget() {
  const { data, isLoading, isError } = useQuery({
    queryKey: ['recall', 'due-today'],
    queryFn: fetchSchedulesDueToday,
  })

  return (
    <WidgetCard title="Today's Recall">
      {isLoading && <p className="text-sm text-gray-500">Loading…</p>}
      {isError && <p className="text-sm text-red-600">Couldn't load recall schedule.</p>}

      {data && data.length === 0 && <WidgetUnavailable reason="No revisions due today." />}

      {data && data.length > 0 && (
        <ul className="space-y-2">
          {data.map((schedule) => (
            <li key={schedule.id} className="flex justify-between text-sm">
              <span className="text-gray-800">{schedule.topic_id}</span>
              <span className="text-gray-500">Due {schedule.next_revision}</span>
            </li>
          ))}
        </ul>
      )}
    </WidgetCard>
  )
}
