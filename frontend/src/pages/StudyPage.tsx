import { useState } from 'react'
import { BookSelector } from '../features/study/BookSelector'
import { CitationsList } from '../features/study/CitationsList'
import { ConfidenceBadge } from '../features/study/ConfidenceBadge'
import { QuestionForm } from '../features/study/QuestionForm'
import { RelatedTopicsList } from '../features/study/RelatedTopicsList'
import { SubjectSelector } from '../features/study/SubjectSelector'
import { useStudyQuery } from '../hooks/useStudy'

export function StudyPage() {
  const [askedQuestion, setAskedQuestion] = useState<string | null>(null)
  const [selectedBookIds, setSelectedBookIds] = useState<string[]>([])
  const [selectedSubjects, setSelectedSubjects] = useState<string[]>([])
  const studyQuery = useStudyQuery()

  function handleAsk(question: string) {
    setAskedQuestion(question)
    studyQuery.mutate({ question, document_ids: selectedBookIds, subjects: selectedSubjects })
  }

  return (
    <div className="space-y-6">
      <div className="rounded-lg bg-white p-6 shadow-sm">
        <h1 className="text-lg font-semibold text-gray-900">Ask the Study Agent</h1>
        <p className="mt-1 text-sm text-gray-600">
          Ask a question about your textbook content and get a grounded answer with citations.
        </p>
        <div className="mt-4 flex flex-wrap gap-4">
          <BookSelector selectedIds={selectedBookIds} onChange={setSelectedBookIds} />
          <SubjectSelector selectedSubjects={selectedSubjects} onChange={setSelectedSubjects} />
        </div>
        <div className="mt-4">
          <QuestionForm onSubmit={handleAsk} isPending={studyQuery.isPending} />
        </div>
      </div>

      {studyQuery.isPending && <p className="text-sm text-gray-500">Thinking…</p>}

      {studyQuery.isError && (
        <p className="rounded-lg bg-red-50 p-4 text-sm text-red-700">Couldn't get an answer. Please try again.</p>
      )}

      {studyQuery.isSuccess && askedQuestion && (
        <div className="space-y-4 rounded-lg bg-white p-6 shadow-sm">
          <div className="flex items-start justify-between gap-4">
            <p className="text-sm text-gray-500">
              <span className="font-medium text-gray-700">Q:</span> {askedQuestion}
            </p>
            <ConfidenceBadge confidence={studyQuery.data.confidence} />
          </div>

          <p className="text-sm whitespace-pre-wrap text-gray-900">{studyQuery.data.answer}</p>

          <div>
            <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Citations</h2>
            <div className="mt-2">
              <CitationsList citations={studyQuery.data.citations} />
            </div>
          </div>

          <div>
            <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Related topics</h2>
            <div className="mt-2">
              <RelatedTopicsList topics={studyQuery.data.related_topics} />
            </div>
          </div>
        </div>
      )}
    </div>
  )
}
