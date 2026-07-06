export interface NavItem {
  label: string
  href: string
  enabled: boolean
}

// Mirrors the backend's domain routers (docs: study/tests/plans/progress/
// recall/documents). Only Dashboard has a page today - the rest are listed so
// the shell reflects the real product scope, but stay disabled until their
// pages exist.
export const navItems: NavItem[] = [
  { label: 'Dashboard', href: '/', enabled: true },
  { label: 'Study', href: '/study', enabled: true },
  { label: 'Tests', href: '/tests', enabled: true },
  { label: 'Plans', href: '/plans', enabled: true },
  { label: 'Progress', href: '/progress', enabled: true },
  { label: 'Recall', href: '/recall', enabled: true },
  { label: 'Knowledge Base', href: '/knowledge-base', enabled: true },
  { label: 'Calendar', href: '/calendar', enabled: true },
  { label: 'Settings', href: '/settings', enabled: true },
]
