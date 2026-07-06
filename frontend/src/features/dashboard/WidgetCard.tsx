import type { ReactNode } from 'react'

interface WidgetCardProps {
  title: string
  children: ReactNode
}

export function WidgetCard({ title, children }: WidgetCardProps) {
  return (
    <section className="rounded-lg bg-white p-5 shadow-sm">
      <h2 className="text-sm font-semibold tracking-wide text-gray-500 uppercase">{title}</h2>
      <div className="mt-3">{children}</div>
    </section>
  )
}
