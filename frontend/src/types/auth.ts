export const Role = {
  Student: 'student',
  Admin: 'admin',
} as const

export type Role = (typeof Role)[keyof typeof Role]

export interface RegisterRequest {
  email: string
  password: string
  role?: Role
}

export interface LoginRequest {
  email: string
  password: string
}

export interface RefreshRequest {
  refresh_token: string
}

export interface LogoutRequest {
  refresh_token: string
}

export interface TokenResponse {
  access_token: string
  refresh_token: string
  token_type: string
}

export interface UserResponse {
  id: string
  email: string
  role: Role
  is_active: boolean
  created_at: string
}
