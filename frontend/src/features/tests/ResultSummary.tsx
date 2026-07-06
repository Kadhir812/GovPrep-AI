interface ResultSummaryProps {
  score: number
  correct: number
  wrong: number
  percentage: number
}

export function ResultSummary({ correct, wrong, percentage }: ResultSummaryProps) {
  return (
    <div className="rounded-lg bg-white p-6 shadow-sm">
      <h1 className="text-lg font-semibold text-gray-900">Result</h1>
      <div className="mt-4 grid grid-cols-3 gap-4 text-center">
        <div>
          <p className="text-2xl font-semibold text-gray-900">{percentage.toFixed(0)}%</p>
          <p className="text-xs text-gray-500">Score</p>
        </div>
        <div>
          <p className="text-2xl font-semibold text-green-600">{correct}</p>
          <p className="text-xs text-gray-500">Correct</p>
        </div>
        <div>
          <p className="text-2xl font-semibold text-red-600">{wrong}</p>
          <p className="text-xs text-gray-500">Wrong</p>
        </div>
      </div>
    </div>
  )
}
