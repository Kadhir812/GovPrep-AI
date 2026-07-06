export interface CalendarEvent {
  id: string | null
  summary: string
  description: string | null
  location: string | null
  start: string
  end: string
  timezone: string
  html_link: string | null
}

export interface StudyTaskEvent {
  plan_date: string
  day_type: string
  subject: string | null
  hours: number
  event: CalendarEvent
}

export interface RevisionEvent {
  topic_id: string
  next_revision: string
  event: CalendarEvent
}
