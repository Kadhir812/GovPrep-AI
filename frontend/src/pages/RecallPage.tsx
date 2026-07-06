import { RecallSummary } from '../features/recall/RecallSummary'
import { RecallTopicRow } from '../features/recall/RecallTopicRow'
import { useCompleteRevision, useRecallSchedules, useUpdateConfidence } from '../hooks/useRecall'

export function RecallPage() {
  const schedulesQuery = useRecallSchedules()
  const completeRevision = useCompleteRevision()
  const updateConfidence = useUpdateConfidence()

  if (schedulesQuery.isLoading) {
    return <p className="text-sm text-gray-500 dark:text-gray-400">Loading recall schedule…</p>
  }

  if (schedulesQuery.isError || !schedulesQuery.data) {
    return <p className="text-sm text-red-600">Couldn't load your recall schedule.</p>
  }

  const topics = schedulesQuery.data

  if (topics.length === 0) {
    return (
      <p className="text-sm text-gray-500 italic dark:text-gray-400">
        No topics tracked yet — study a topic on the Study page or record study time on the Progress page first.
      </p>
    )
  }

  const sorted = [...topics].sort((a, b) => {
    if (a.schedule && b.schedule) return a.schedule.next_revision.localeCompare(b.schedule.next_revision)
    if (a.schedule) return -1
    if (b.schedule) return 1
    return a.topicId.localeCompare(b.topicId)
  })

  return (
    <div className="space-y-6">
      <RecallSummary topics={topics} />

      <div className="space-y-4">
        {sorted.map((topic) => (
          <RecallTopicRow
            key={topic.topicId}
            topic={topic}
            onUpdateConfidence={(topicId, confidence) => updateConfidence.mutate({ topic_id: topicId, confidence })}
            onCompleteRevision={(topicId, accuracy, confidence) =>
              completeRevision.mutate({ topic_id: topicId, accuracy, confidence })
            }
            updateConfidencePending={updateConfidence.isPending}
            completePending={completeRevision.isPending}
          />
        ))}
      </div>
    </div>
  )
}
