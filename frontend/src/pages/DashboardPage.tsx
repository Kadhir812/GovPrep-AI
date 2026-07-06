import { ProgressSummaryWidget } from '../features/dashboard/ProgressSummaryWidget'
import { RecentActivityWidget } from '../features/dashboard/RecentActivityWidget'
import { TodaysRecallWidget } from '../features/dashboard/TodaysRecallWidget'
import { TodaysTasksWidget } from '../features/dashboard/TodaysTasksWidget'
import { UpcomingTestsWidget } from '../features/dashboard/UpcomingTestsWidget'

export function DashboardPage() {
  return (
    <div className="grid grid-cols-1 gap-4 md:grid-cols-2 xl:grid-cols-3">
      <TodaysTasksWidget />
      <TodaysRecallWidget />
      <UpcomingTestsWidget />
      <ProgressSummaryWidget />
      <RecentActivityWidget />
    </div>
  )
}
