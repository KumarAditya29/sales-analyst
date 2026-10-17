import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'

// The browser calls /api/...; the dev server forwards it to FastAPI without the /api prefix.
export default defineConfig({
  plugins: [react()],
  server: {
    proxy: {
      '/api': { target: 'http://localhost:8000', rewrite: (path) => path.replace(/^\/api/, '') },
    },
  },
})
