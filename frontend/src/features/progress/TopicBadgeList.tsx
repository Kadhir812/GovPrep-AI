interface TopicBadgeListProps {
  topics: string[]
  emptyMessage: string
  tone: 'strong' | 'weak'
}

const TONE_STYLES: Record<TopicBadgeListProps['tone'], string> = {
  strong: 'bg-green-50 text-green-700',
  weak: 'bg-red-50 text-red-700',
}

export function TopicBadgeList({ topics, emptyMessage, tone }: TopicBadgeListProps) {
  if (topics.length === 0) {
    return <p className="text-sm text-gray-500 italic">{emptyMessage}</p>
  }

  return (
    <ul className="flex flex-wrap gap-2">
      {topics.map((topic) => (
        <li key={topic} className={`rounded-full px-3 py-1 text-xs font-medium ${TONE_STYLES[tone]}`}>
          {topic}
        </li>
      ))}
    </ul>
  )
}
