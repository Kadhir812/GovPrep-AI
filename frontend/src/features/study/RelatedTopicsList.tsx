interface RelatedTopicsListProps {
  topics: string[]
}

export function RelatedTopicsList({ topics }: RelatedTopicsListProps) {
  if (topics.length === 0) {
    return <p className="text-sm text-gray-500 italic">No related topics suggested.</p>
  }

  return (
    <ul className="flex flex-wrap gap-2">
      {topics.map((topic) => (
        <li key={topic} className="rounded-full bg-blue-50 px-3 py-1 text-xs font-medium text-blue-700">
          {topic}
        </li>
      ))}
    </ul>
  )
}
