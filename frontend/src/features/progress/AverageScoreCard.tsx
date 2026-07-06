interface AverageScoreCardProps {
  averageScore: number | null
}

export function AverageScoreCard({ averageScore }: AverageScoreCardProps) {
  return (
    <div className="rounded-lg bg-white p-6 shadow-sm">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Average Score</h2>
      <p className="mt-4 text-3xl font-semibold text-gray-900">
        {averageScore === null ? (
          <span className="text-lg font-normal text-gray-400 italic">Not scored yet</span>
        ) : (
          `${Math.round(averageScore * 100)}%`
        )}
      </p>
    </div>
  )
}
