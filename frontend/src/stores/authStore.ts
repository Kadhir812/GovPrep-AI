import { tokenStorage } from '../lib/tokenStorage'

type Listener = () => void

const listeners = new Set<Listener>()
let isAuthenticated = tokenStorage.getAccessToken() !== null

function emit(): void {
  for (const listener of listeners) listener()
}

export const authStore = {
  subscribe(listener: Listener): () => void {
    listeners.add(listener)
    return () => listeners.delete(listener)
  },

  getSnapshot(): boolean {
    return isAuthenticated
  },

  setAuthenticated(value: boolean): void {
    isAuthenticated = value
    emit()
  },
}
