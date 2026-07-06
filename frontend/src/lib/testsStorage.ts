import type { CreateTestResponse } from '../types/tests'

const IN_PROGRESS_TEST_KEY = 'tests:in_progress_test'
const LAST_ATTEMPT_ID_KEY = 'tests:last_attempt_id'

// POST /tests returns the full test + questions, but there's no GET /tests/{id}
// to re-fetch them - so an in-progress (not yet submitted) test is cached here
// to survive a reload. Once submitted, GET /attempts/{id}/result and
// .../analytics both work by id, so only the attempt_id itself needs caching.
export const testsStorage = {
  getInProgressTest(): CreateTestResponse | null {
    const raw = localStorage.getItem(IN_PROGRESS_TEST_KEY)
    if (!raw) return null
    try {
      return JSON.parse(raw) as CreateTestResponse
    } catch {
      return null
    }
  },

  setInProgressTest(test: CreateTestResponse): void {
    localStorage.setItem(IN_PROGRESS_TEST_KEY, JSON.stringify(test))
  },

  clearInProgressTest(): void {
    localStorage.removeItem(IN_PROGRESS_TEST_KEY)
  },

  getLastAttemptId(): string | null {
    return localStorage.getItem(LAST_ATTEMPT_ID_KEY)
  },

  setLastAttemptId(attemptId: string): void {
    localStorage.setItem(LAST_ATTEMPT_ID_KEY, attemptId)
  },

  clearLastAttemptId(): void {
    localStorage.removeItem(LAST_ATTEMPT_ID_KEY)
  },
}
