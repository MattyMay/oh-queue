import { fileURLToPath, URL } from 'node:url'

import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'

// https://vite.dev/config/
export default defineConfig({
  plugins: [vue(), vueDevTools()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    // Listen on all interfaces so the dev server is reachable from the host
    // when running inside a container.
    host: true,
    port: 5173,
    // Proxy API calls to the FastAPI backend during local development so the
    // browser talks to a single origin (no CORS needed). Inside the dev
    // container this proxy runs server-side, so it targets the compose
    // service name (http://backend:8000); on the host it defaults to
    // localhost. Override with VITE_API_PROXY_TARGET.
    proxy: {
      '/api': {
        target: process.env.VITE_API_PROXY_TARGET ?? 'http://localhost:8000',
        changeOrigin: true,
      },
    },
    // On Docker Desktop (macOS/Windows) file events may not cross the bind
    // mount; uncomment to fall back to polling for HMR.
    // watch: { usePolling: true },
  },
})
