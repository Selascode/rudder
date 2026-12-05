import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'
import { mergeConfig } from 'vite'
import base from './vite.config'

/**
 * Essai sur téléphone (DEC-050) : la même PWA, servie en HTTPS sur le réseau local (port
 * 5174, le 5173 reste au poste de travail). Certificat auto-signé créé par
 * `scripts/certificat-telephone.sh` ; l'API reste joignable par le même proxy `/api`.
 */
const certificat = (nom: string) => readFileSync(fileURLToPath(new URL(`./.certificats/${nom}`, import.meta.url)))

export default mergeConfig(base, {
  server: {
    host: '0.0.0.0',
    port: 5174,
    strictPort: true,
    https: { key: certificat('telephone.key'), cert: certificat('telephone.crt') },
  },
})
