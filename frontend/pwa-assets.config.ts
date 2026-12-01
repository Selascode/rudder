import { defineConfig, minimal2023Preset as preset } from '@vite-pwa/assets-generator/config'

// Icônes PWA générées depuis le SVG officiel (symbole seul) : npm run generate-pwa-assets.
// Fond blanc pour les icônes « maskable » et Apple (le logo se pose sur fond clair, doc 05).
export default defineConfig({
  headLinkOptions: { preset: '2023' },
  preset: {
    ...preset,
    maskable: { ...preset.maskable, resizeOptions: { background: '#FFFFFF' } },
    apple: { ...preset.apple, resizeOptions: { background: '#FFFFFF' } },
  },
  images: ['public/assets/logo-rudder-icon.svg'],
})
