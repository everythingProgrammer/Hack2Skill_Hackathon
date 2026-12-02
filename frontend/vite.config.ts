import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The dev server forwards every /api request to the FastAPI backend,
// so the browser only ever talks to one address and we avoid CORS setup.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': 'http://127.0.0.1:8000',
    },
  },
})
