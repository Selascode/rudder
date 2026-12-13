import react from '@vitejs/plugin-react'
import { defineConfig } from 'vitest/config'

// Configuration de test séparée de vite.config.ts (sans PWA ni Tailwind).
export default defineConfig({
  plugins: [react()],
  test: {
    environment: 'jsdom',
    include: ['src/**/*.test.{ts,tsx}'], // `e2e/` appartient à Playwright
    setupFiles: ['./src/test/setup.ts'],
    css: false,
    restoreMocks: true,
  },
})
