import { fileURLToPath, URL } from 'node:url'
import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import vueDevTools from 'vite-plugin-vue-devtools'

// https://vite.dev/config/
const enableDevTools = process.env.npm_lifecycle_event === 'dev'

export default defineConfig({
  plugins: [vue(), enableDevTools && vueDevTools()].filter(Boolean),
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '0.0.0.0',     // 允许外部访问
    port: 5173,
    allowedHosts: ['c0ca40871305.ngrok-free.app']  // 允许所有域名访问（开发环境）或者具体的域名allowedHosts: ['01243ec33a4f.ngrok-free.app']
  },
})
