import { defineConfig } from 'vite'

// In dev (`npm run dev`), vite serves the client and proxies the websocket
// to the Python server; in production the Python server serves the built
// client itself and no proxy is involved.
export default defineConfig({
  server: {
    proxy: {
      '/ws': { target: 'ws://127.0.0.1:8000', ws: true },
    },
  },
  build: { target: 'es2022' },
})
