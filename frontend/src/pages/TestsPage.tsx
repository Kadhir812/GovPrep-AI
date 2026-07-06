import { useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { AnalyticsPanel } from '../features/tests/AnalyticsPanel'
import { AnswerSheet } from '../features/tests/AnswerSheet'
import { GenerateTestForm } from '../features/tests/GenerateTestForm'
import { ResultSummary } from '../features/tests/ResultSummary'
import { useCreateTest, useSubmitTest, useSyncTestProgress, useTestAnalytics, useTestResult } from '../hooks/useTests'
import { testsStorage } from '../lib/testsStorage'
import type { CreateTestRequest, CreateTestResponse } from '../types/tests'

export function TestsPage() {
  const [test, setTest] = useState<CreateTestResponse | null>(() => testsStorage.getInProgressTest())
  const [attemptId, setAttemptId] = useState<string | null>(() => testsStorage.getLastAttemptId())
  const [answers, setAnswers] = useState<Record<string, string>>({})

  const queryClient = useQueryClient()
  const createTest = useCreateTest()
  const submitTest = useSubmitTest()
  const syncProgress = useSyncTestProgress()
  const resultQuery = useTestResult(attemptId)
  const analyticsQuery = useTestAnalytics(attemptId)

  function handleGenerate(request: CreateTestRequest) {
    createTest.mutate(request, {
      onSuccess: (created) => {
        testsStorage.clearLastAttemptId()
        testsStorage.setInProgressTest(created)
        setAttemptId(null)
        setAnswers({})
        setTest(created)
      },
    })
  }

  function handleAnswer(questionId: string, answerText: string) {
    setAnswers((prev) => ({ ...prev, [questionId]: answerText }))
  }

  function handleSubmit() {
    if (!test) return
    submitTest.mutate(
      {
        testId: test.test_id,
        request: {
          student_answers: Object.entries(answers).map(([questionId, answerText]) => ({
            question_id: questionId,
            answer_text: answerText,
          })),
        },
      },
      {
        onSuccess: (result) => {
          testsStorage.clearInProgressTest()
          testsStorage.setLastAttemptId(result.attempt_id)
          setTest(null)
          setAttemptId(result.attempt_id)

          // `test.topic` is the chapter the test was generated for - the
          // same topic_id this attempt's score gets synced under.
          // POST /tests/attempts/{id}/sync-progress get-or-creates that
          // topic_progress row server-side (TestProgressSyncService),
          // unlike PATCH /progress/score which 404s for a topic that's
          // never been studied before.
          if (test.topic) {
            syncProgress.mutate(
              { attemptId: result.attempt_id, chapter: test.topic },
              { onSuccess: () => queryClient.invalidateQueries({ queryKey: ['progress'] }) },
            )
          }
        },
      },
    )
  }

  function handleTakeAnother() {
    testsStorage.clearInProgressTest()
    testsStorage.clearLastAttemptId()
    setTest(null)
    setAttemptId(null)
    setAnswers({})
  }

  if (attemptId) {
    return (
      <div className="space-y-6">
        {resultQuery.isLoading && <p className="text-sm text-gray-500">Loading result…</p>}
        {resultQuery.isError && <p className="text-sm text-red-600">Couldn't load the result.</p>}
        {resultQuery.data && (
          <ResultSummary
            score={resultQuery.data.score}
            correct={resultQuery.data.correct}
            wrong={resultQuery.data.wrong}
            percentage={resultQuery.data.percentage}
          />
        )}

        {analyticsQuery.isLoading && <p className="text-sm text-gray-500">Loading analytics…</p>}
        {analyticsQuery.isError && <p className="text-sm text-red-600">Couldn't load analytics.</p>}
        {analyticsQuery.data && <AnalyticsPanel analytics={analyticsQuery.data} />}

        {syncProgress.isError && (
          <p className="text-sm text-red-600">Couldn't sync this score to your topic progress.</p>
        )}

        <button
          type="button"
          onClick={handleTakeAnother}
          className="w-full rounded bg-gray-800 py-2 text-sm text-white transition hover:bg-gray-900"
        >
          Take another test
        </button>
      </div>
    )
  }

  if (test) {
    return (
      <AnswerSheet
        test={test}
        answers={answers}
        onAnswer={handleAnswer}
        onSubmit={handleSubmit}
        isPending={submitTest.isPending}
        isError={submitTest.isError}
      />
    )
  }

  return (
    <GenerateTestForm onSubmit={handleGenerate} isPending={createTest.isPending} isError={createTest.isError} />
  )
}
