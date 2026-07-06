interface OverallProgressCardProps {
  completion: number
}

export function OverallProgressCard({ completion }: OverallProgressCardProps) {
  const percent = Math.round(completion * 100)

  return (
    <div className="rounded-lg bg-white p-6 shadow-sm">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Overall Progress</h2>
      <div className="mt-4 flex items-center gap-4">
        <p className="text-3xl font-semibold text-gray-900">{percent}%</p>
        <div className="h-2 flex-1 rounded-full bg-gray-100">
          <div className="h-2 rounded-full bg-blue-600" style={{ width: `${percent}%` }} />
        </div>
      </div>
    </div>
  )
}
