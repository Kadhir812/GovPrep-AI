import { useState, type FormEvent } from 'react'
import type { CreateTestRequest } from '../../types/tests'

interface GenerateTestFormProps {
  onSubmit: (request: CreateTestRequest) => void
  isPending: boolean
  isError: boolean
}

export function GenerateTestForm({ onSubmit, isPending, isError }: GenerateTestFormProps) {
  const [chapter, setChapter] = useState('')
  const [subject, setSubject] = useState('')
  const [difficulty, setDifficulty] = useState('medium')
  const [questionCount, setQuestionCount] = useState('5')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    onSubmit({
      chapter: chapter.trim(),
      subject: subject.trim(),
      difficulty,
      question_count: Number(questionCount),
    })
  }

  return (
    <div className="mx-auto max-w-lg rounded-lg bg-white p-6 shadow-sm">
      <h1 className="text-lg font-semibold text-gray-900">Generate a test</h1>
      <p className="mt-1 text-sm text-gray-600">Pick a chapter and subject to generate MCQs from your textbook.</p>

      <form className="mt-4 space-y-4" onSubmit={handleSubmit}>
        <div>
          <label htmlFor="chapter" className="block text-sm font-medium text-gray-700">
            Chapter
          </label>
          <input
            id="chapter"
            type="text"
            required
            placeholder="Political Ideologies"
            value={chapter}
            onChange={(event) => setChapter(event.target.value)}
            className="mt-1 w-full rounded border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="subject" className="block text-sm font-medium text-gray-700">
            Subject
          </label>
          <input
            id="subject"
            type="text"
            required
            placeholder="Political Science"
            value={subject}
            onChange={(event) => setSubject(event.target.value)}
            className="mt-1 w-full rounded border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
          />
        </div>

        <div>
          <label htmlFor="difficulty" className="block text-sm font-medium text-gray-700">
            Difficulty
          </label>
          <select
            id="difficulty"
            value={difficulty}
            onChange={(event) => setDifficulty(event.target.value)}
            className="mt-1 w-full rounded border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
          >
            <option value="easy">Easy</option>
            <option value="medium">Medium</option>
            <option value="hard">Hard</option>
          </select>
        </div>

        <div>
          <label htmlFor="questionCount" className="block text-sm font-medium text-gray-700">
            Number of questions
          </label>
          <input
            id="questionCount"
            type="number"
            required
            min={1}
            max={50}
            value={questionCount}
            onChange={(event) => setQuestionCount(event.target.value)}
            className="mt-1 w-full rounded border border-gray-300 px-3 py-2 focus:border-blue-500 focus:outline-none"
          />
        </div>

        {isError && (
          <p className="text-sm text-red-600">Could not generate the test. Check your inputs and try again.</p>
        )}

        <button
          type="submit"
          disabled={isPending}
          className="w-full rounded bg-blue-600 py-2 text-white transition hover:bg-blue-700 disabled:opacity-50"
        >
          {isPending ? 'Generating…' : 'Generate test'}
        </button>
      </form>
    </div>
  )
}
