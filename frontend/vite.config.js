import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// https://vite.dev/config/
export default defineConfig({
  plugins: [react()],
  server: {
    // Dev only: the Django backend runs on :8000, so /api calls are
    // proxied and the app works without CORS configuration locally.
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
