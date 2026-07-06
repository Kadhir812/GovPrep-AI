import { useState, type FormEvent } from 'react'

interface CompleteRevisionFormProps {
  onSubmit: (accuracy: number, confidence: number | null) => void
  onCancel: () => void
  isPending: boolean
}

export function CompleteRevisionForm({ onSubmit, onCancel, isPending }: CompleteRevisionFormProps) {
  const [accuracy, setAccuracy] = useState('80')
  const [confidence, setConfidence] = useState('')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSubmit(Number(accuracy) / 100, confidence === '' ? null : Number(confidence) / 100)
  }

  return (
    <form
      onSubmit={handleSubmit}
      className="mt-3 space-y-2 rounded border border-gray-200 p-3 dark:border-gray-600"
    >
      <div>
        <label className="block text-xs font-medium text-gray-600 dark:text-gray-300">Accuracy (%)</label>
        <input
          type="number"
          min={0}
          max={100}
          required
          value={accuracy}
          onChange={(event) => setAccuracy(event.target.value)}
          className="mt-1 w-full rounded border border-gray-300 px-2 py-1 text-sm dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
        />
      </div>
      <div>
        <label className="block text-xs font-medium text-gray-600 dark:text-gray-300">Confidence (%, optional)</label>
        <input
          type="number"
          min={0}
          max={100}
          value={confidence}
          onChange={(event) => setConfidence(event.target.value)}
          className="mt-1 w-full rounded border border-gray-300 px-2 py-1 text-sm dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
        />
      </div>
      <div className="flex gap-2">
        <button
          type="submit"
          disabled={isPending}
          className="rounded bg-blue-600 px-3 py-1.5 text-sm text-white transition hover:bg-blue-700 disabled:opacity-50"
        >
          {isPending ? 'Saving…' : 'Complete revision'}
        </button>
        <button
          type="button"
          onClick={onCancel}
          className="rounded bg-gray-100 px-3 py-1.5 text-sm text-gray-700 transition hover:bg-gray-200 dark:bg-gray-700 dark:text-gray-200 dark:hover:bg-gray-600"
        >
          Cancel
        </button>
      </div>
    </form>
  )
}
