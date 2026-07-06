interface ConfidenceBadgeProps {
  confidence: number
}

export function ConfidenceBadge({ confidence }: ConfidenceBadgeProps) {
  const percent = Math.round(confidence * 100)
  const style =
    confidence === 0
      ? 'bg-gray-100 text-gray-600'
      : confidence >= 0.7
        ? 'bg-green-100 text-green-800'
        : confidence >= 0.4
          ? 'bg-yellow-100 text-yellow-800'
          : 'bg-red-100 text-red-800'

  return (
    <span className={`inline-block shrink-0 rounded-full px-2.5 py-0.5 text-xs font-medium ${style}`}>
      Confidence: {percent}%
    </span>
  )
}
