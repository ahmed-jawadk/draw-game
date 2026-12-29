import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'
import tailwindcss from '@tailwindcss/vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.VITE_BACKEND_URL || 'http://127.0.0.1:8000'
  return {
    plugins: [vue(), tailwindcss()],
    resolve: { alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) } },
    server: {
      host: true, // listen on the LAN too, so phones can join
      port: 5173,
      proxy: {
        // The browser talks to the Vite dev server; Vite forwards WebSockets to Daphne.
        '/ws': { target: backend, ws: true, changeOrigin: false },
        '/api': { target: backend },
      },
    },
  }
})
