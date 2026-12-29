import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'
import tailwindcss from '@tailwindcss/vite'

// In development the browser only ever talks to Vite, which passes /api on to Python.
// That way no port or cross-origin setting can break the connection.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    proxy: { '/api': process.env.SONORA_API || 'http://127.0.0.1:8000' },
  },
})
