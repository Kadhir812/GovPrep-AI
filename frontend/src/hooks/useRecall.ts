import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { progressService } from '../services/progressService'
import { recallService } from '../services/recallService'
import type { CompleteRevisionRequest, RecallSchedule, UpdateConfidenceRequest } from '../types/recall'

export interface TopicRecallState {
  topicId: string
  schedule: RecallSchedule | null
}

async function fetchRecallSchedules(): Promise<TopicRecallState[]> {
  // No endpoint lists a user's recall schedules directly - GET /recall/schedule
  // takes one topic_id at a time. Composed from the topic_ids the Progress
  // API already gives us, same pattern as the Dashboard's Today's Recall
  // widget and the Calendar page's Sync Recall topic picker.
  const snapshot = await progressService.get()
  const results = await Promise.allSettled(
    snapshot.topics.map((topic) => recallService.getSchedule(topic.topic_id)),
  )
  return snapshot.topics.map((topic, index) => {
    const result = results[index]
    return {
      topicId: topic.topic_id,
      schedule: result.status === 'fulfilled' ? result.value : null,
    }
  })
}

export function useRecallSchedules() {
  return useQuery({
    queryKey: ['recall', 'schedules'],
    queryFn: fetchRecallSchedules,
  })
}

export function useUpdateConfidence() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: UpdateConfidenceRequest) => recallService.updateConfidence(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['recall', 'schedules'] })
    },
  })
}

export function useCompleteRevision() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: CompleteRevisionRequest) => recallService.completeRevision(request),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['recall', 'schedules'] })
    },
  })
}
