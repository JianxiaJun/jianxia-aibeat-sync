import { defineConfig } from 'vite'
import vue from '@vitejs/plugin-vue'
import { fileURLToPath, URL } from 'node:url'

const packaged = process.env.VITE_JIANXIA_PACKAGED === '1'
const displayVersion = packaged ? '1.00' : '0.3.0'

export default defineConfig({
  plugins: [
    vue(),
    {
      name: 'jianxia-display-version',
      transformIndexHtml(html) {
        return html.replaceAll('v0.3.0', `v${displayVersion}`)
      },
    },
  ],
  resolve: {
    alias: {
      '@': fileURLToPath(new URL('./src', import.meta.url)),
    },
  },
  server: {
    host: '127.0.0.1',
    port: 5173,
    strictPort: true,
    proxy: {
      '/api': { target: 'http://127.0.0.1:8765', changeOrigin: true },
      '/outputs': { target: 'http://127.0.0.1:8765', changeOrigin: true },
    },
  },
  build: {
    target: 'es2022',
    outDir: 'dist',
    emptyOutDir: true,
    sourcemap: false,
  },
})
