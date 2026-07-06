import { useState } from 'react'
import type { TopicRecallState } from '../../hooks/useRecall'
import { CompleteRevisionForm } from './CompleteRevisionForm'
import { RecallStatusBadge } from './RecallStatusBadge'
import { UpdateConfidenceControl } from './UpdateConfidenceControl'

interface RecallTopicRowProps {
  topic: TopicRecallState
  onUpdateConfidence: (topicId: string, confidence: number) => void
  onCompleteRevision: (topicId: string, accuracy: number, confidence: number | null) => void
  updateConfidencePending: boolean
  completePending: boolean
}

export function RecallTopicRow({
  topic,
  onUpdateConfidence,
  onCompleteRevision,
  updateConfidencePending,
  completePending,
}: RecallTopicRowProps) {
  const [showRevisionForm, setShowRevisionForm] = useState(false)
  const schedule = topic.schedule

  return (
    <div className="rounded-lg bg-white p-5 shadow-sm dark:bg-gray-800">
      <div className="flex items-center justify-between">
        <span className="text-sm font-medium text-gray-900 dark:text-gray-100">{topic.topicId}</span>
        <RecallStatusBadge nextRevision={schedule?.next_revision ?? null} />
      </div>

      {schedule ? (
        <dl className="mt-3 grid grid-cols-2 gap-2 text-xs text-gray-600 sm:grid-cols-4 dark:text-gray-400">
          <div>
            <dt>Next revision</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">{schedule.next_revision}</dd>
          </div>
          <div>
            <dt>Accuracy</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">
              {schedule.accuracy === null ? '—' : `${Math.round(schedule.accuracy * 100)}%`}
            </dd>
          </div>
          <div>
            <dt>Confidence</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">
              {schedule.confidence === null ? '—' : `${Math.round(schedule.confidence * 100)}%`}
            </dd>
          </div>
          <div>
            <dt>Missed</dt>
            <dd className="font-medium text-gray-900 dark:text-gray-100">{schedule.missed_count}</dd>
          </div>
        </dl>
      ) : (
        <p className="mt-3 text-sm text-gray-500 italic dark:text-gray-400">
          No recall schedule yet — completing your first revision below creates it.
        </p>
      )}

      <div className="mt-4 space-y-3">
        <div className="flex flex-wrap items-center gap-4">
          {schedule && (
            <UpdateConfidenceControl
              currentConfidence={schedule.confidence}
              onSubmit={(confidence) => onUpdateConfidence(topic.topicId, confidence)}
              isPending={updateConfidencePending}
            />
          )}

          {!showRevisionForm && (
            <button
              type="button"
              onClick={() => setShowRevisionForm(true)}
              className="rounded bg-blue-600 px-3 py-1.5 text-sm text-white transition hover:bg-blue-700"
            >
              Complete revision
            </button>
          )}
        </div>

        {showRevisionForm && (
          <CompleteRevisionForm
            isPending={completePending}
            onCancel={() => setShowRevisionForm(false)}
            onSubmit={(accuracy, confidence) => {
              onCompleteRevision(topic.topicId, accuracy, confidence)
              setShowRevisionForm(false)
            }}
          />
        )}
      </div>
    </div>
  )
}
