import type { AnalyticsResponse } from '../../types/tests'

interface AnalyticsPanelProps {
  analytics: AnalyticsResponse
}

export function AnalyticsPanel({ analytics }: AnalyticsPanelProps) {
  return (
    <div className="rounded-lg bg-white p-6 shadow-sm">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">Analytics</h2>

      <div className="mt-4 grid grid-cols-2 gap-4 text-sm">
        <div>
          <p className="text-gray-500">Accuracy</p>
          <p className="font-medium text-gray-900">{Math.round(analytics.accuracy * 100)}%</p>
        </div>
        <div>
          <p className="text-gray-500">Score</p>
          <p className="font-medium text-gray-900">{analytics.score}</p>
        </div>
      </div>

      <div className="mt-4 grid grid-cols-2 gap-4 text-sm">
        <div>
          <p className="text-gray-500">Strong topics</p>
          {analytics.strong_topics.length === 0 ? (
            <p className="text-gray-400 italic">None</p>
          ) : (
            <ul className="mt-1 flex flex-wrap gap-1">
              {analytics.strong_topics.map((topic) => (
                <li key={topic} className="rounded-full bg-green-50 px-2 py-0.5 text-xs text-green-700">
                  {topic}
                </li>
              ))}
            </ul>
          )}
        </div>
        <div>
          <p className="text-gray-500">Weak topics</p>
          {analytics.weak_topics.length === 0 ? (
            <p className="text-gray-400 italic">None</p>
          ) : (
            <ul className="mt-1 flex flex-wrap gap-1">
              {analytics.weak_topics.map((topic) => (
                <li key={topic} className="rounded-full bg-red-50 px-2 py-0.5 text-xs text-red-700">
                  {topic}
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      {analytics.difficulty_breakdown.length > 0 && (
        <div className="mt-4">
          <p className="mb-2 text-sm text-gray-500">Difficulty breakdown</p>
          <table className="min-w-full divide-y divide-gray-200 text-sm">
            <thead>
              <tr>
                <th className="px-2 py-1 text-left font-medium text-gray-500">Difficulty</th>
                <th className="px-2 py-1 text-right font-medium text-gray-500">Correct</th>
                <th className="px-2 py-1 text-right font-medium text-gray-500">Total</th>
                <th className="px-2 py-1 text-right font-medium text-gray-500">Accuracy</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-gray-100">
              {analytics.difficulty_breakdown.map((entry) => (
                <tr key={entry.difficulty}>
                  <td className="px-2 py-1 text-gray-800 capitalize">{entry.difficulty}</td>
                  <td className="px-2 py-1 text-right text-gray-600">{entry.correct}</td>
                  <td className="px-2 py-1 text-right text-gray-600">{entry.total}</td>
                  <td className="px-2 py-1 text-right text-gray-600">{Math.round(entry.accuracy * 100)}%</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
