import { apiClient } from '../lib/axios'
import { tokenStorage } from '../lib/tokenStorage'
import type {
  LoginRequest,
  LogoutRequest,
  RefreshRequest,
  RegisterRequest,
  TokenResponse,
  UserResponse,
} from '../types/auth'

export const authService = {
  async register(request: RegisterRequest): Promise<UserResponse> {
    const { data } = await apiClient.post<UserResponse>('/auth/register', request)
    return data
  },

  async login(request: LoginRequest): Promise<TokenResponse> {
    const { data } = await apiClient.post<TokenResponse>('/auth/login', request)
    tokenStorage.setTokens(data.access_token, data.refresh_token)
    return data
  },

  async refresh(request: RefreshRequest): Promise<TokenResponse> {
    const { data } = await apiClient.post<TokenResponse>('/auth/refresh', request)
    tokenStorage.setTokens(data.access_token, data.refresh_token)
    return data
  },

  async logout(request: LogoutRequest): Promise<void> {
    await apiClient.post('/auth/logout', request)
    tokenStorage.clear()
  },

  async me(): Promise<UserResponse> {
    const { data } = await apiClient.get<UserResponse>('/auth/me')
    return data
  },
}
