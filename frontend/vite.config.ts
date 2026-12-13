import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig } from 'vite'
import { VitePWA } from 'vite-plugin-pwa'

import type { ProxyOptions } from 'vite'

// Proxy /api → API locale (même origine : ni CORS ni cookie tiers). Le cookie de refresh,
// posé par l'API avec Path=/auth, est réécrit en /api/auth pour suivre le préfixe.
const proxyApi: Record<string, ProxyOptions> = {
  '/api': {
    // API_PROXY_TARGET : pour viser un uvicorn lancé hors Docker (ex. http://localhost:8001).
    target: process.env.API_PROXY_TARGET ?? 'http://localhost:8000',
    changeOrigin: true,
    rewrite: (chemin) => chemin.replace(/^\/api/, ''),
    cookiePathRewrite: { '/auth': '/api/auth' },
  },
}

export default defineConfig({
  plugins: [
    react(),
    tailwindcss(),
    ...(process.env.CAPACITOR === '1'
      ? []
      : [
          VitePWA({
            registerType: 'autoUpdate',
            injectRegister: 'auto',
            // Service worker uniquement dans le build : jamais en développement.
            devOptions: { enabled: false },
            // Pas d'`includeAssets` : `globPatterns` couvre déjà icônes et favicon. Les lister deux
            // fois faisait échouer l'installation du précache (entrées en conflit) : le service
            // worker s'activait sans rien mettre en cache, et l'application ne s'ouvrait pas hors
            // ligne (DEC-042). Même raison pour les icônes du manifeste.
            includeManifestIcons: false,
            manifest: {
              name: 'Rudder — devis vocaux pour le BTP',
              short_name: 'Rudder',
              description: 'Créez vos devis à la voix, directement sur le chantier.',
              lang: 'fr',
              start_url: '/',
              scope: '/',
              display: 'standalone',
              theme_color: '#17243A',
              background_color: '#F5F7F8',
              icons: [
                { src: 'assets/pwa-64x64.png', sizes: '64x64', type: 'image/png' },
                { src: 'assets/pwa-192x192.png', sizes: '192x192', type: 'image/png' },
                { src: 'assets/pwa-512x512.png', sizes: '512x512', type: 'image/png' },
                { src: 'assets/maskable-icon-512x512.png', sizes: '512x512', type: 'image/png', purpose: 'maskable' },
              ],
            },
            workbox: {
              globPatterns: ['**/*.{js,css,html,woff2,png,svg,ico}'],
              navigateFallback: 'index.html',
              navigateFallbackDenylist: [/^\/api\//],
              // zxcvbn (~1 Mo de dictionnaires) n'est pas précaché : chargé et mis en cache au premier usage.
              globIgnores: ['**/zxcvbn-*.js'],
              runtimeCaching: [
                {
                  urlPattern: ({ url }) => /\/assets\/zxcvbn-.*\.js$/.test(url.pathname),
                  handler: 'CacheFirst',
                  options: { cacheName: 'zxcvbn', expiration: { maxEntries: 10 } },
                },
              ],
            },
          }),
        ]),
  ],
  build: {
    // Le chunk zxcvbn (~1,1 Mo, dictionnaires) dépasse le seuil par défaut : il est voulu et
    // chargé à la demande, jamais dans le bundle initial ni dans le précache.
    chunkSizeWarningLimit: 1200,
    rollupOptions: {
      output: {
        // Bibliothèque et dictionnaires zxcvbn dans un chunk nommé, chargé à la demande.
        manualChunks: (id) => (id.includes('@zxcvbn-ts') ? 'zxcvbn' : undefined),
      },
    },
  },
  server: { port: 5173, strictPort: true, allowedHosts: ['.trycloudflare.com'], proxy: proxyApi },
  preview: { port: 4173, strictPort: true, proxy: proxyApi },
})
