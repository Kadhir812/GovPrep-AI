import { AverageScoreCard } from '../features/progress/AverageScoreCard'
import { OverallProgressCard } from '../features/progress/OverallProgressCard'
import { StudyHoursCard } from '../features/progress/StudyHoursCard'
import { SubjectProgressList } from '../features/progress/SubjectProgressList'
import { TopicBadgeList } from '../features/progress/TopicBadgeList'
import { useProgressAnalytics } from '../hooks/useProgress'

export function ProgressPage() {
  const { data, isLoading, isError } = useProgressAnalytics()

  if (isLoading) {
    return <p className="text-sm text-gray-500">Loading progress…</p>
  }

  if (isError || !data) {
    return <p className="text-sm text-red-600">Couldn't load your progress.</p>
  }

  return (
    <div className="space-y-6">
      <div className="grid grid-cols-1 gap-4 md:grid-cols-3">
        <OverallProgressCard completion={data.overall_completion} />
        <StudyHoursCard studyHours={data.study_hours} />
        <AverageScoreCard averageScore={data.average_score} />
      </div>

      <div className="rounded-lg bg-white p-6 shadow-sm">
        <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Subject Progress</h2>
        <div className="mt-4">
          <SubjectProgressList subjects={data.subject_completion} />
        </div>
      </div>

      <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
        <div className="rounded-lg bg-white p-6 shadow-sm">
          <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Strong Topics</h2>
          <div className="mt-3">
            <TopicBadgeList topics={data.strong_topics} tone="strong" emptyMessage="No strong topics yet." />
          </div>
        </div>
        <div className="rounded-lg bg-white p-6 shadow-sm">
          <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Weak Topics</h2>
          <div className="mt-3">
            <TopicBadgeList topics={data.weak_topics} tone="weak" emptyMessage="No weak topics yet." />
          </div>
        </div>
      </div>
    </div>
  )
}
