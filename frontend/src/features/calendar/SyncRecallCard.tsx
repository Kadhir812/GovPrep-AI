import { useState, type FormEvent } from 'react'
import { useProgressSnapshot } from '../../hooks/useProgress'
import { getApiErrorMessage } from '../../lib/errorMessage'
import type { RevisionEvent } from '../../types/calendarEvents'
import { CalendarEventItem } from './CalendarEventItem'

interface SyncRecallCardProps {
  onSync: (topicId: string) => void
  isPending: boolean
  error: unknown
  result: RevisionEvent | undefined
  connected: boolean
}

export function SyncRecallCard({ onSync, isPending, error, result, connected }: SyncRecallCardProps) {
  const [topicId, setTopicId] = useState('')
  const { data: snapshot } = useProgressSnapshot()
  const knownTopics = snapshot?.topics.map((topic) => topic.topic_id) ?? []

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = topicId.trim()
    if (!trimmed) return
    onSync(trimmed)
  }

  return (
    <div className="rounded-lg bg-white p-6 shadow-sm">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Sync Recall</h2>
      <p className="mt-3 text-sm text-gray-600">
        Generates (or regenerates) a topic's recall schedule and creates its revision event.
      </p>

      {!connected && <p className="mt-2 text-sm text-amber-600">Connect Google Calendar first.</p>}
      {Boolean(error) && (
        <p className="mt-2 text-sm text-red-600">
          {getApiErrorMessage(error, "Couldn't sync recall for that topic.")}
        </p>
      )}

      <form className="mt-3 flex gap-2" onSubmit={handleSubmit}>
        <input
          type="text"
          required
          list="known-topics"
          placeholder="Topic id, e.g. 8.1 Liberalism"
          value={topicId}
          onChange={(event) => setTopicId(event.target.value)}
          className="flex-1 rounded border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
        />
        <datalist id="known-topics">
          {knownTopics.map((topic) => (
            <option key={topic} value={topic} />
          ))}
        </datalist>
        <button
          type="submit"
          disabled={isPending || !connected}
          className="rounded bg-blue-600 px-4 py-2 text-sm text-white transition hover:bg-blue-700 disabled:opacity-50"
        >
          {isPending ? 'Syncing…' : 'Sync'}
        </button>
      </form>

      {result && (
        <div className="mt-4 space-y-2">
          <p className="text-sm text-gray-600">
            Next revision for <span className="font-medium text-gray-800">{result.topic_id}</span>:{' '}
            {result.next_revision}
          </p>
          <ul className="rounded border border-gray-200 p-2">
            <CalendarEventItem event={result.event} />
          </ul>
        </div>
      )}
    </div>
  )
}
