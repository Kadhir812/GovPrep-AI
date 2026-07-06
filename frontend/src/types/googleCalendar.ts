export interface AuthorizationUrlResponse {
  authorization_url: string
}

export interface GoogleCalendarStatusResponse {
  connected: boolean
  scope?: string | null
  expires_at?: string | null
}
