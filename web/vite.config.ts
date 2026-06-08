import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const apiProxy = {
  '/api': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
  },
  '/media': {
    target: 'http://127.0.0.1:8000',
    changeOrigin: true,
  },
} as const

export default defineConfig({
  plugins: [react()],
  server: {
    port: 5173,
    // Listen on all interfaces (LAN), same as `npm run dev -- --host 0.0.0.0`
    host: true,
    proxy: { ...apiProxy },
  },
  preview: {
    port: 4173,
    host: true,
    proxy: { ...apiProxy },
  },
})
