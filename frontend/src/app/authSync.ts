import { setOnUnauthorized } from '../lib/axios'
import { authStore } from '../stores/authStore'

// Wires the Axios client's refresh-failure hook to the auth store, so a
// dead refresh token (interceptor-detected, outside React) flips
// `isAuthenticated` and every ProtectedRoute reacts immediately.
setOnUnauthorized(() => authStore.setAuthenticated(false))
