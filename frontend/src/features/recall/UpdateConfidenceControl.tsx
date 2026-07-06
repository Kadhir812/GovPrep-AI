import { useState, type FormEvent } from 'react'

interface UpdateConfidenceControlProps {
  currentConfidence: number | null
  onSubmit: (confidence: number) => void
  isPending: boolean
}

export function UpdateConfidenceControl({ currentConfidence, onSubmit, isPending }: UpdateConfidenceControlProps) {
  const [value, setValue] = useState(currentConfidence !== null ? String(Math.round(currentConfidence * 100)) : '')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (value === '') return
    onSubmit(Number(value) / 100)
  }

  return (
    <form onSubmit={handleSubmit} className="flex items-center gap-2">
      <label className="text-xs text-gray-500 dark:text-gray-400">Confidence (%)</label>
      <input
        type="number"
        min={0}
        max={100}
        value={value}
        onChange={(event) => setValue(event.target.value)}
        className="w-16 rounded border border-gray-300 px-2 py-1 text-sm dark:border-gray-600 dark:bg-gray-700 dark:text-gray-100"
      />
      <button
        type="submit"
        disabled={isPending || value === ''}
        className="rounded bg-gray-100 px-2 py-1 text-xs text-gray-700 transition hover:bg-gray-200 disabled:opacity-50 dark:bg-gray-700 dark:text-gray-200 dark:hover:bg-gray-600"
      >
        {isPending ? 'Saving…' : 'Update'}
      </button>
    </form>
  )
}
