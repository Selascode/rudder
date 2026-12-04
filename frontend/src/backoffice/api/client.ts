import createClient from 'openapi-fetch'
import type { paths } from './schema'

/**
 * Jeton de l'équipe (DEC-046, DEC-047) : en mémoire seulement, jamais dans le stockage du
 * navigateur (lisible par un script injecté). Recharger la page redemande mot de passe et
 * code TOTP. Un 401 de l'API (jeton expiré, membre désactivé) ferme la session.
 */
let jeton: string | null = null
const surExpiration = new Set<() => void>()

export const jetonEquipe = {
  lire: () => jeton,
  definir: (valeur: string) => {
    jeton = valeur
  },
  effacer: () => {
    jeton = null
  },
  /** Abonnement à la fin de session imposée par l'API ; renvoie la désinscription. */
  ecouterExpiration: (rappel: () => void) => {
    surExpiration.add(rappel)
    return () => {
      surExpiration.delete(rappel)
    }
  },
}

/** Préfixe de l'API du back-office (proxy `/bo-api` en développement, DEC-047). */
export const BO_API_URL: string = import.meta.env.VITE_BACKOFFICE_API_URL ?? '/bo-api'

/** Client typé d'après backend/openapi-backoffice.json (npm run api:types:backoffice). */
export const apiBo = createClient<paths>({ baseUrl: BO_API_URL })

apiBo.use({
  onRequest({ request }) {
    if (jeton) request.headers.set('Authorization', `Bearer ${jeton}`)
    return request
  },
  onResponse({ request, response }) {
    if (response.status === 401 && jeton && !new URL(request.url, window.location.href).pathname.endsWith('/admin/connexion')) {
      jeton = null
      for (const rappel of surExpiration) rappel()
    }
    return response
  },
})
