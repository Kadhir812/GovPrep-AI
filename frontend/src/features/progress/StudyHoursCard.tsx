interface StudyHoursCardProps {
  studyHours: number
}

export function StudyHoursCard({ studyHours }: StudyHoursCardProps) {
  return (
    <div className="rounded-lg bg-white p-6 shadow-sm">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Study Hours</h2>
      <p className="mt-4 text-3xl font-semibold text-gray-900">{studyHours.toFixed(1)}h</p>
    </div>
  )
}
