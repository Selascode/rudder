import { lireJeton } from '../auth/jeton'
import { rafraichirSession } from '../auth/rafraichir'

/** Les routes /auth/* gèrent elles-mêmes leurs erreurs : jamais de refresh automatique. */
const estRouteAuth = (url: string): boolean => new URL(url, 'http://local').pathname.includes('/auth/')

function avecJeton(requete: Request, jeton: string | null): Request {
  if (jeton) requete.headers.set('Authorization', `Bearer ${jeton}`)
  return requete
}

/**
 * `fetch` utilisé par le client API : ajoute le Bearer, et sur une 401 tente **un** refresh
 * puis rejoue la requête une seule fois avec le nouveau jeton.
 */
export function creerFetchAuthentifie(base: typeof fetch = fetch) {
  return async (requete: Request): Promise<Response> => {
    const copie = requete.clone()
    const reponse = await base(avecJeton(requete, lireJeton()))
    if (reponse.status !== 401 || estRouteAuth(requete.url)) return reponse
    const nouveauJeton = await rafraichirSession(base)
    if (!nouveauJeton) return reponse
    return base(avecJeton(copie, nouveauJeton))
  }
}
