import { themeStorage, type ThemePreference } from '../lib/themeStorage'

type Listener = () => void
type ResolvedTheme = 'light' | 'dark'

const listeners = new Set<Listener>()
let preference: ThemePreference = themeStorage.get()

function systemPrefersDark(): boolean {
  return window.matchMedia('(prefers-color-scheme: dark)').matches
}

function resolve(pref: ThemePreference): ResolvedTheme {
  return pref === 'system' ? (systemPrefersDark() ? 'dark' : 'light') : pref
}

function applyToDocument(): void {
  const resolved = resolve(preference)
  document.documentElement.classList.toggle('dark', resolved === 'dark')
  document.documentElement.setAttribute('data-theme', resolved)
}

function emit(): void {
  for (const listener of listeners) listener()
}

// Applied at module load (imported once in main.tsx) so the correct class
// is on <html> before the first paint, not just after some component
// happens to mount and call useTheme().
applyToDocument()

window.matchMedia('(prefers-color-scheme: dark)').addEventListener('change', () => {
  if (preference === 'system') {
    applyToDocument()
    emit()
  }
})

export const themeStore = {
  subscribe(listener: Listener): () => void {
    listeners.add(listener)
    return () => listeners.delete(listener)
  },

  getPreference(): ThemePreference {
    return preference
  },

  getResolved(): ResolvedTheme {
    return resolve(preference)
  },

  setPreference(next: ThemePreference): void {
    preference = next
    themeStorage.set(next)
    applyToDocument()
    emit()
  },
}
