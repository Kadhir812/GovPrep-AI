import { WidgetCard } from './WidgetCard'
import { WidgetUnavailable } from './WidgetUnavailable'

export function UpcomingTestsWidget() {
  return (
    <WidgetCard title="Upcoming Tests">
      <WidgetUnavailable reason="Not available yet — there's no API to list your tests, only to fetch a result by attempt ID." />
    </WidgetCard>
  )
}
