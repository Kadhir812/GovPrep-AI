import { useState, type FormEvent } from 'react'

interface QuestionFormProps {
  onSubmit: (question: string) => void
  isPending: boolean
}

export function QuestionForm({ onSubmit, isPending }: QuestionFormProps) {
  const [question, setQuestion] = useState('')

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    const trimmed = question.trim()
    if (!trimmed) return
    onSubmit(trimmed)
  }

  return (
    <form onSubmit={handleSubmit} className="flex gap-3">
      <textarea
        rows={3}
        required
        placeholder="Ask a question about your textbook, e.g. Compare Liberalism and Federalism"
        value={question}
        onChange={(event) => setQuestion(event.target.value)}
        className="flex-1 resize-none rounded border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
      />
      <button
        type="submit"
        disabled={isPending}
        className="self-start rounded bg-blue-600 px-4 py-2 text-sm text-white transition hover:bg-blue-700 disabled:opacity-50"
      >
        {isPending ? 'Asking…' : 'Ask'}
      </button>
    </form>
  )
}
