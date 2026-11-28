import { fileURLToPath, URL } from 'node:url'
import { defineConfig, loadEnv } from 'vite'
import vue from '@vitejs/plugin-vue'

// 保留基础插件
export default defineConfig(({ mode }) => ({
  plugins: [vue()],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    proxy: {
      '/api': {
        target: loadEnv(mode, process.cwd(), '').BACKEND_URL || 'http://127.0.0.1:5000',
        changeOrigin: true,
      },
    },
  },
}))

