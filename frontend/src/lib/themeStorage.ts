export type ThemePreference = 'light' | 'dark' | 'system'

const THEME_KEY = 'settings:theme'

export const themeStorage = {
  get(): ThemePreference {
    const raw = localStorage.getItem(THEME_KEY)
    return raw === 'light' || raw === 'dark' || raw === 'system' ? raw : 'system'
  },

  set(theme: ThemePreference): void {
    localStorage.setItem(THEME_KEY, theme)
  },
}
