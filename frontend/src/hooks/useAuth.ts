import { useSyncExternalStore } from 'react'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { authService } from '../services/authService'
import { tokenStorage } from '../lib/tokenStorage'
import { authStore } from '../stores/authStore'
import type { LoginRequest, RegisterRequest } from '../types/auth'

export function useIsAuthenticated(): boolean {
  return useSyncExternalStore(authStore.subscribe, authStore.getSnapshot)
}

export function useCurrentUser() {
  const isAuthenticated = useIsAuthenticated()
  return useQuery({
    queryKey: ['auth', 'me'],
    queryFn: () => authService.me(),
    enabled: isAuthenticated,
    retry: false,
  })
}

export function useLogin() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (request: LoginRequest) => authService.login(request),
    onSuccess: () => {
      authStore.setAuthenticated(true)
      queryClient.invalidateQueries({ queryKey: ['auth', 'me'] })
    },
  })
}

export function useRegister() {
  return useMutation({
    mutationFn: (request: RegisterRequest) => authService.register(request),
  })
}

export function useLogout() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const refreshToken = tokenStorage.getRefreshToken()
      if (refreshToken) {
        await authService.logout({ refresh_token: refreshToken })
      } else {
        tokenStorage.clear()
      }
    },
    onSuccess: () => {
      authStore.setAuthenticated(false)
      queryClient.removeQueries({ queryKey: ['auth', 'me'] })
    },
  })
}
