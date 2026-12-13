import { defineConfig, devices } from '@playwright/test'

// Tests de bout en bout (DEC-077) : la PWA construite comme en production, l'API, le worker IA
// et une base jetable. Prérequis : `docker compose up -d db minio mailpit`.
const URL_PWA = 'http://localhost:4174'
const CI = Boolean(process.env.CI)

export default defineConfig({
  testDir: 'e2e',
  // Un parcours qui ne passe qu'au second essai est un échec : pas de nouvelle tentative.
  retries: 0,
  forbidOnly: CI,
  workers: CI ? 2 : undefined,
  fullyParallel: true,
  timeout: 60_000,
  expect: { timeout: 10_000 },
  reporter: CI ? [['github'], ['html', { open: 'never' }]] : [['list']],
  use: {
    ...devices['Pixel 7'], // l'artisan est sur le chantier, son client ouvre le devis sur son téléphone
    baseURL: URL_PWA,
    locale: 'fr-FR',
    timezoneId: 'Europe/Paris',
    trace: 'retain-on-failure',
    screenshot: 'only-on-failure',
    permissions: ['microphone'],
    launchOptions: { args: ['--use-fake-ui-for-media-stream', '--use-fake-device-for-media-stream'] },
  },
  webServer: [
    {
      name: 'API et worker',
      command: 'uv run python -m scripts.pile_e2e',
      cwd: '../backend',
      url: 'http://127.0.0.1:8010/health',
      timeout: 120_000,
      gracefulShutdown: { signal: 'SIGTERM', timeout: 10_000 },
    },
    {
      name: 'PWA',
      command: 'npx vite build --logLevel warn && npx vite preview --port 4174',
      env: { API_PROXY_TARGET: 'http://127.0.0.1:8010' },
      url: URL_PWA,
      timeout: 120_000,
    },
  ],
})
