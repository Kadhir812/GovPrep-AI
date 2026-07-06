import { useState, type FormEvent } from 'react'
import type { CreatePlanRequest } from '../../types/plans'

interface CreatePlanFormProps {
  onSubmit: (request: CreatePlanRequest) => void
  isPending: boolean
  isError: boolean
}

export function CreatePlanForm({ onSubmit, isPending, isError }: CreatePlanFormProps) {
  const [examDate, setExamDate] = useState('')
  const [dailyHours, setDailyHours] = useState('4')
  const [subjectsInput, setSubjectsInput] = useState('')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const subjects = subjectsInput
      .split(',')
      .map((subject) => subject.trim())
      .filter((subject) => subject.length > 0)

    onSubmit({
      exam_date: examDate,
      daily_hours: Number(dailyHours),
      subjects,
    })
  }

  return (
    <div className="mx-auto max-w-lg rounded-lg bg-white p-6 shadow-sm">
      <h1 className="text-lg font-semibold text-gray-900">Create a study plan</h1>
      <p className="mt-1 text-sm text-gray-600">
        Tell us your exam date, how many hours you can study each day, and your subjects.
      </p>

      <form className="mt-4 space-y-4" onSubmit={handleSubmit}>
        <div>
          <label htmlFor="examDate" className="block text-sm font-medium text-gray-700">
            Exam date
          </label>
          <input
            id="examDate"
            type="date"
            required
            value={examDate}
            onChange={(event) => setExamDate(event.target.value)}
            className="mt-1 w-full rounded border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="dailyHours" className="block text-sm font-medium text-gray-700">
            Daily study hours
          </label>
          <input
            id="dailyHours"
            type="number"
            required
            min={0.5}
            step={0.5}
            value={dailyHours}
            onChange={(event) => setDailyHours(event.target.value)}
            className="mt-1 w-full rounded border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="subjects" className="block text-sm font-medium text-gray-700">
            Subjects
          </label>
          <input
            id="subjects"
            type="text"
            required
            placeholder="History, Polity, Economy"
            value={subjectsInput}
            onChange={(event) => setSubjectsInput(event.target.value)}
            className="mt-1 w-full rounded border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
          />
          <p className="mt-1 text-xs text-gray-500">Comma-separated.</p>
        </div>

        {isError && (
          <p className="text-sm text-red-600">Could not create the plan. Check your inputs and try again.</p>
        )}

        <button
          type="submit"
          disabled={isPending}
          className="w-full rounded bg-blue-600 py-2 text-white transition hover:bg-blue-700 disabled:opacity-50"
        >
          {isPending ? 'Creating plan…' : 'Create plan'}
        </button>
      </form>
    </div>
  )
}
