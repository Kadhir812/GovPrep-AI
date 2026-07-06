import type { QuestionResponse } from '../../types/tests'

interface QuestionCardProps {
  question: QuestionResponse
  index: number
  answer: string | undefined
  onAnswer: (answerText: string) => void
}

export function QuestionCard({ question, index, answer, onAnswer }: QuestionCardProps) {
  return (
    <div className="rounded-lg bg-white p-5 shadow-sm">
      <p className="text-sm font-medium text-gray-900">
        {index + 1}. {question.question_text}
      </p>

      {question.options ? (
        <div className="mt-3 space-y-2">
          {question.options.map((option) => (
            <label key={option} className="flex items-center gap-2 text-sm text-gray-700">
              <input
                type="radio"
                name={`question-${question.id}`}
                value={option}
                checked={answer === option}
                onChange={() => onAnswer(option)}
                className="text-blue-600 focus:ring-blue-500"
              />
              {option}
            </label>
          ))}
        </div>
      ) : (
        <input
          type="text"
          value={answer ?? ''}
          onChange={(event) => onAnswer(event.target.value)}
          placeholder="Type your answer"
          className="mt-3 w-full rounded border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none"
        />
      )}
    </div>
  )
}
