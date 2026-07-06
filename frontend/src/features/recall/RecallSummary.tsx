import { isDueToday, isOverdue } from '../../lib/recallDate'
import type { TopicRecallState } from '../../hooks/useRecall'

interface RecallSummaryProps {
  topics: TopicRecallState[]
}

const TONE_CLASSES = {
  red: 'text-red-600',
  amber: 'text-amber-600',
  blue: 'text-blue-600',
  gray: 'text-gray-500 dark:text-gray-400',
} as const

function SummaryTile({ label, value, tone }: { label: string; value: number; tone: keyof typeof TONE_CLASSES }) {
  return (
    <div className="rounded-lg bg-white p-4 text-center shadow-sm dark:bg-gray-800">
      <p className={`text-2xl font-semibold ${TONE_CLASSES[tone]}`}>{value}</p>
      <p className="text-xs text-gray-500 dark:text-gray-400">{label}</p>
    </div>
  )
}

export function RecallSummary({ topics }: RecallSummaryProps) {
  const overdue = topics.filter((topic) => topic.schedule && isOverdue(topic.schedule.next_revision)).length
  const dueToday = topics.filter((topic) => topic.schedule && isDueToday(topic.schedule.next_revision)).length
  const upcoming = topics.filter(
    (topic) => topic.schedule && !isOverdue(topic.schedule.next_revision) && !isDueToday(topic.schedule.next_revision),
  ).length
  const notScheduled = topics.filter((topic) => !topic.schedule).length

  return (
    <div className="grid grid-cols-2 gap-4 sm:grid-cols-4">
      <SummaryTile label="Overdue" value={overdue} tone="red" />
      <SummaryTile label="Due today" value={dueToday} tone="amber" />
      <SummaryTile label="Upcoming" value={upcoming} tone="blue" />
      <SummaryTile label="Not scheduled" value={notScheduled} tone="gray" />
    </div>
  )
}
