import type { CreateTestResponse } from '../../types/tests'
import { QuestionCard } from './QuestionCard'

interface AnswerSheetProps {
  test: CreateTestResponse
  answers: Record<string, string>
  onAnswer: (questionId: string, answerText: string) => void
  onSubmit: () => void
  isPending: boolean
  isError: boolean
}

export function AnswerSheet({ test, answers, onAnswer, onSubmit, isPending, isError }: AnswerSheetProps) {
  const answeredCount = test.questions.filter((question) => (answers[question.id] ?? '').trim().length > 0).length
  const allAnswered = answeredCount === test.questions.length

  return (
    <div className="space-y-4">
      <div className="rounded-lg bg-white p-6 shadow-sm">
        <h1 className="text-lg font-semibold text-gray-900">{test.title}</h1>
        {test.topic && <p className="mt-1 text-sm text-gray-600">{test.topic}</p>}
        <p className="mt-1 text-sm text-gray-500">
          {answeredCount} of {test.total_questions} answered
        </p>
      </div>

      {test.questions
        .slice()
        .sort((a, b) => a.order_index - b.order_index)
        .map((question, index) => (
          <QuestionCard
            key={question.id}
            question={question}
            index={index}
            answer={answers[question.id]}
            onAnswer={(answerText) => onAnswer(question.id, answerText)}
          />
        ))}

      <div className="rounded-lg bg-white p-6 shadow-sm">
        {isError && <p className="mb-3 text-sm text-red-600">Could not submit the test. Please try again.</p>}
        <button
          type="button"
          onClick={onSubmit}
          disabled={!allAnswered || isPending}
          className="w-full rounded bg-blue-600 py-2 text-white transition hover:bg-blue-700 disabled:opacity-50"
        >
          {isPending ? 'Submitting…' : allAnswered ? 'Submit test' : `Answer all ${test.total_questions} questions to submit`}
        </button>
      </div>
    </div>
  )
}
