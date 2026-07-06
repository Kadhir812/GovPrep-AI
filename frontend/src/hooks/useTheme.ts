import { useSyncExternalStore } from 'react'
import { themeStore } from '../stores/themeStore'
import type { ThemePreference } from '../lib/themeStorage'

export function useTheme() {
  const preference = useSyncExternalStore(themeStore.subscribe, themeStore.getPreference)
  const resolved = useSyncExternalStore(themeStore.subscribe, themeStore.getResolved)

  return {
    preference,
    resolved,
    setPreference: (next: ThemePreference) => themeStore.setPreference(next),
  }
}
