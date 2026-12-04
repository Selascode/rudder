import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { fileURLToPath } from 'node:url'
import { defineConfig, type ProxyOptions } from 'vite'

// Back-office de l'équipe (M7, DEC-046, DEC-047) : application distincte de la PWA des
// artisans. Racine `backoffice/`, sortie `dist-backoffice/`, sans PWA ni service worker : le
// bundle des artisans ne contient jamais ce code, et celui-ci se déploie à part (accès
// restreint). `/bo-api` vise l'API du back-office (conteneur `backoffice`, port 8001).
const proxyBackoffice: Record<string, ProxyOptions> = {
  '/bo-api': {
    target: process.env.BACKOFFICE_PROXY_TARGET ?? 'http://localhost:8001',
    changeOrigin: true,
    rewrite: (chemin) => chemin.replace(/^\/bo-api/, ''),
  },
}

export default defineConfig({
  root: 'backoffice',
  publicDir: '../public',
  plugins: [react(), tailwindcss()],
  // `/src/…` : sources partagées hors de la racine `backoffice/` (même chemin en dev et au build).
  resolve: { alias: [{ find: /^\/src\//, replacement: fileURLToPath(new URL('./src/', import.meta.url)) }] },
  build: { outDir: '../dist-backoffice', emptyOutDir: true },
  server: { port: 5175, strictPort: true, proxy: proxyBackoffice, fs: { allow: ['..'] } },
  preview: { port: 4175, strictPort: true, proxy: proxyBackoffice },
})
