import { defineConfig } from 'vite'
import react from '@vitejs/plugin-react'

const proxy = { '/api/flood': 'http://127.0.0.1:8000' }

export default defineConfig({
  cacheDir: '.vite-cache',
  plugins: [react()],
  server: { proxy },
  preview: { proxy },
})
