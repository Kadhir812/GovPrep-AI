import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    // Allows access via a Cloudflare Tunnel (trycloudflare.com) for sharing
    // the local dev server - each tunnel gets a new random subdomain, so the
    // leading dot allowlists the whole domain rather than one run's hostname.
    allowedHosts: ['.trycloudflare.com'],
  },
})
