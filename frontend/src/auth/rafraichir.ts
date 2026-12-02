import { API_BASE_URL } from '../config'
import { definirJeton } from './jeton'

let enCours: Promise<string | null> | null = null

/**
 * Obtient un nouveau jeton d'accès via le cookie de refresh (`POST /auth/refresh`).
 *
 * Un seul appel à la fois : des requêtes concurrentes qui reçoivent une 401 partagent le
 * même refresh. C'est indispensable, car le refresh token est **rotatif** : le rejouer
 * déclencherait la révocation de toutes les sessions (DEC-004).
 */
export function rafraichirSession(fetchImpl: typeof fetch = fetch): Promise<string | null> {
  enCours ??= (async () => {
    try {
      const reponse = await fetchImpl(`${API_BASE_URL}/auth/refresh`, {
        method: 'POST',
        credentials: 'include',
      })
      if (!reponse.ok) {
        definirJeton(null)
        return null
      }
      const corps = (await reponse.json()) as { access_token: string }
      definirJeton(corps.access_token)
      return corps.access_token
    } catch {
      definirJeton(null)
      return null
    } finally {
      enCours = null
    }
  })()
  return enCours
}
