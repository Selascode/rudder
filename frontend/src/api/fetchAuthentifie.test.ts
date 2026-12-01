import { beforeEach, describe, expect, it, vi } from 'vitest'
import { definirJeton, lireJeton } from '../auth/jeton'
import { creerFetchAuthentifie } from './fetchAuthentifie'

const URL_API = 'http://localhost/api'
const json = (statut: number, corps: unknown = {}) =>
  new Response(JSON.stringify(corps), { status: statut, headers: { 'Content-Type': 'application/json' } })

/** Faux backend : /auth/refresh rend "nouveau" (ou échoue), /me exige "Bearer nouveau". */
function fauxBackend(refreshOk = true) {
  return vi.fn(async (entree: RequestInfo | URL, init?: RequestInit) => {
    // Le refresh est appelé avec une URL relative (/api/auth/refresh) : valide dans le
    // navigateur, mais Node refuse d'en faire une Request. On la reconnaît donc par sa chaîne.
    const url = entree instanceof Request ? entree.url : String(entree)
    if (url.endsWith('/auth/refresh')) {
      return refreshOk ? json(200, { access_token: 'nouveau', token_type: 'bearer' }) : json(401)
    }
    const auth = entree instanceof Request ? entree.headers.get('Authorization') : new Headers(init?.headers).get('Authorization')
    return auth === 'Bearer nouveau' ? json(200, { ok: true }) : json(401)
  })
}
const appelsRefresh = (mock: ReturnType<typeof fauxBackend>) =>
  mock.mock.calls.filter(([entree]) => String(entree instanceof Request ? entree.url : entree).endsWith('/auth/refresh')).length

describe('creerFetchAuthentifie', () => {
  beforeEach(() => definirJeton(null))

  it('ajoute le Bearer du jeton en mémoire', async () => {
    definirJeton('nouveau')
    const base = fauxBackend()
    const reponse = await creerFetchAuthentifie(base)(new Request(`${URL_API}/me`))
    expect(reponse.status).toBe(200)
    expect(appelsRefresh(base)).toBe(0)
  })

  it('sur 401, ne lance qu’un seul refresh pour des requêtes concurrentes, puis les rejoue', async () => {
    definirJeton('expire')
    const base = fauxBackend()
    const f = creerFetchAuthentifie(base)
    const reponses = await Promise.all([1, 2, 3].map(() => f(new Request(`${URL_API}/me`))))
    expect(reponses.map((r) => r.status)).toEqual([200, 200, 200])
    expect(appelsRefresh(base)).toBe(1)
    expect(lireJeton()).toBe('nouveau')
  })

  it('si le refresh échoue, rend la 401 et oublie le jeton', async () => {
    definirJeton('expire')
    const base = fauxBackend(false)
    const reponse = await creerFetchAuthentifie(base)(new Request(`${URL_API}/me`))
    expect(reponse.status).toBe(401)
    expect(lireJeton()).toBeNull()
  })

  it('ne tente jamais de refresh sur une route /auth/*', async () => {
    const base = fauxBackend()
    const reponse = await creerFetchAuthentifie(base)(new Request(`${URL_API}/auth/login`, { method: 'POST' }))
    expect(reponse.status).toBe(401)
    expect(appelsRefresh(base)).toBe(0)
  })
})
