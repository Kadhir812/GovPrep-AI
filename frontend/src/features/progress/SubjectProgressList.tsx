import type { SubjectCompletionResponse } from '../../types/progress'

interface SubjectProgressListProps {
  subjects: SubjectCompletionResponse[]
}

export function SubjectProgressList({ subjects }: SubjectProgressListProps) {
  if (subjects.length === 0) {
    return <p className="text-sm text-gray-500 italic">No subject progress recorded yet.</p>
  }

  return (
    <ul className="space-y-4">
      {subjects.map((subject) => {
        const percent = Math.round(subject.completion * 100)
        return (
          <li key={subject.subject}>
            <div className="flex items-center justify-between text-sm">
              <span className="font-medium text-gray-800">{subject.subject}</span>
              <span className="text-gray-500">
                {percent}% · {subject.study_hours.toFixed(1)}h
              </span>
            </div>
            <div className="mt-1 h-2 rounded-full bg-gray-100">
              <div className="h-2 rounded-full bg-blue-600" style={{ width: `${percent}%` }} />
            </div>
          </li>
        )
      })}
    </ul>
  )
}
