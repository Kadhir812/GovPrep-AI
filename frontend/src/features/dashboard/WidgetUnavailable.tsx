interface WidgetUnavailableProps {
  reason: string
}

export function WidgetUnavailable({ reason }: WidgetUnavailableProps) {
  return <p className="text-sm text-gray-500 italic">{reason}</p>
}
