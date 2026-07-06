import type { CalendarEvent } from '../../types/calendarEvents'

interface CalendarEventItemProps {
  event: CalendarEvent
}

export function CalendarEventItem({ event }: CalendarEventItemProps) {
  return (
    <li className="flex items-center justify-between text-sm">
      <span className="text-gray-800">{event.summary}</span>
      <span className="flex items-center gap-2 text-gray-500">
        {new Date(event.start).toLocaleString()}
        {event.html_link && (
          <a
            href={event.html_link}
            target="_blank"
            rel="noopener noreferrer"
            className="text-blue-600 hover:underline"
          >
            Open
          </a>
        )}
      </span>
    </li>
  )
}
