import axios, { AxiosError, type InternalAxiosRequestConfig } from 'axios'
import { tokenStorage } from './tokenStorage'
import type { TokenResponse } from '../types/auth'

const baseURL = import.meta.env.VITE_API_BASE_URL ?? '/api/v1'

export const apiClient = axios.create({ baseURL })

// Interceptor-free instance for the refresh call itself, so a failed
// refresh can never re-enter the response interceptor's refresh flow.
const refreshClient = axios.create({ baseURL })

// Endpoints that must never trigger a refresh-and-retry on 401 - retrying
// them would either loop (refresh) or retry a request that was never
// authenticated to begin with (login/register/logout).
const NO_REFRESH_PATHS = ['/auth/login', '/auth/register', '/auth/refresh', '/auth/logout']

interface RetryableRequestConfig extends InternalAxiosRequestConfig {
  _retry?: boolean
}

let onUnauthorized: (() => void) | null = null

/** Registered by app-level auth state to react to a refresh failure (e.g. redirect to login). */
export function setOnUnauthorized(handler: (() => void) | null): void {
  onUnauthorized = handler
}

apiClient.interceptors.request.use((config) => {
  const accessToken = tokenStorage.getAccessToken()
  if (accessToken) {
    config.headers.set('Authorization', `Bearer ${accessToken}`)
  }
  return config
})

let refreshPromise: Promise<string> | null = null

async function refreshAccessToken(): Promise<string> {
  const refreshToken = tokenStorage.getRefreshToken()
  if (!refreshToken) {
    throw new Error('No refresh token available')
  }
  const { data } = await refreshClient.post<TokenResponse>('/auth/refresh', {
    refresh_token: refreshToken,
  })
  tokenStorage.setTokens(data.access_token, data.refresh_token)
  return data.access_token
}

apiClient.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const originalRequest = error.config as RetryableRequestConfig | undefined
    const isNoRefreshPath = NO_REFRESH_PATHS.some((path) => originalRequest?.url?.includes(path))

    if (error.response?.status !== 401 || !originalRequest || originalRequest._retry || isNoRefreshPath) {
      throw error
    }

    originalRequest._retry = true

    try {
      refreshPromise ??= refreshAccessToken().finally(() => {
        refreshPromise = null
      })
      const accessToken = await refreshPromise
      originalRequest.headers.set('Authorization', `Bearer ${accessToken}`)
      return apiClient(originalRequest)
    } catch (refreshError) {
      tokenStorage.clear()
      onUnauthorized?.()
      throw refreshError
    }
  },
)
