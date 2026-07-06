import { WidgetCard } from './WidgetCard'
import { WidgetUnavailable } from './WidgetUnavailable'

export function TodaysTasksWidget() {
  return (
    <WidgetCard title="Today's Tasks">
      <WidgetUnavailable reason="Not available yet — there's no API to list your study plans, only to fetch one by its known ID." />
    </WidgetCard>
  )
}
