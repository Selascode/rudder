import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, cleanup, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { api } from '../api/client'
import { CLE_CONSENTEMENTS } from '../m1/requetes'
import { ajouterCapture, compterCaptures, synchroniser, viderCaptures } from '../m2/file'
import { routes } from '../routes'
import { conditionsSignees, getParChemin, jetonDeTest, reponseApi } from '../test/rendu'
import { FournisseurSession, RELANCE_HORS_LIGNE_MS } from './FournisseurSession'
import { definirJeton } from './jeton'
import { completerSessionConnue, identiteDuJeton, lireSessionConnue, retenirIdentite } from './sessionConnue'

vi.mock('../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn() } }))
const POST = vi.mocked(api.POST)
const GET = vi.mocked(api.GET)

const MOI = jetonDeTest('u-camille', 'e-atelier')
const consentement = (type: string, revoque_le: string | null = null) => ({
  id: type, type_consentement: type, version_document: '2026-11', accepte_le: '2026-11-26T09:00:00Z', revoque_le,
})

/** Réponse de POST /auth/refresh (appelé par `fetch`, hors client API). */
const refresh = vi.fn<typeof fetch>()
const sansReseau = () => refresh.mockRejectedValue(new TypeError('Failed to fetch'))
const refuse = (statut = 401) => refresh.mockResolvedValue(new Response(null, { status: statut }))
const accepte = (jeton = MOI) => refresh.mockResolvedValue(new Response(JSON.stringify({ access_token: jeton }), { status: 200 }))

/** Session de Camille déjà ouverte une fois sur ce téléphone, dictée autorisée ou non. */
function sessionDejaOuverte(dictee = true) {
  retenirIdentite(MOI)
  completerSessionConnue({ prenom: 'Camille', dictee })
}

/** Application complète, avec la vraie gestion de session (refresh au démarrage). */
function ouvrir(chemin: string) {
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] })
  render(
    <QueryClientProvider client={queryClient}>
      <FournisseurSession>
        <RouterProvider router={routeur} />
      </FournisseurSession>
    </QueryClientProvider>,
  )
  return { routeur, queryClient }
}

beforeEach(async () => {
  POST.mockReset()
  GET.mockReset()
  GET.mockRejectedValue(new TypeError('Failed to fetch')) // serveur injoignable
  refresh.mockReset()
  vi.stubGlobal('fetch', refresh)
  localStorage.clear()
  await viderCaptures()
})
afterEach(() => {
  cleanup()
  definirJeton(null)
  vi.useRealTimers()
  vi.unstubAllGlobals()
})

describe('session connue (DEC-042)', () => {
  it('lit l’identité du jeton sans jamais le conserver', () => {
    expect(identiteDuJeton(MOI)).toEqual({ utilisateur_id: 'u-camille', entreprise_id: 'e-atelier' })
    expect(identiteDuJeton('pas-un-jeton')).toBeNull()
    expect(identiteDuJeton('a.bm9uLWpzb24.c')).toBeNull()
    sessionDejaOuverte()
    expect(lireSessionConnue()).toEqual({ utilisateur_id: 'u-camille', entreprise_id: 'e-atelier', prenom: 'Camille', dictee: true })
    expect(JSON.stringify(localStorage)).not.toContain(MOI)
  })

  it('un autre compte repart de zéro', () => {
    sessionDejaOuverte()
    retenirIdentite(MOI) // même compte : rien n'est perdu
    expect(lireSessionConnue()?.prenom).toBe('Camille')
    retenirIdentite(jetonDeTest('u-autre', 'e-autre'))
    expect(lireSessionConnue()).toEqual({ utilisateur_id: 'u-autre', entreprise_id: 'e-autre', prenom: null, dictee: false })
  })

  it('contenu illisible : ignoré', () => {
    localStorage.setItem('rudder-session-connue', '{"utilisateur_id": 3}')
    expect(lireSessionConnue()).toBeNull()
    localStorage.setItem('rudder-session-connue', 'pas du json')
    expect(lireSessionConnue()).toBeNull()
  })
})

describe('ouverture sans réseau', () => {
  it('s’ouvre sur l’accueil, et la dictée reste sur le téléphone sans rien envoyer', async () => {
    sansReseau()
    sessionDejaOuverte()
    ouvrir('/accueil')
    expect(await screen.findByRole('heading', { name: 'Bonjour Camille' })).toBeInTheDocument()
    expect(screen.getByText(/Hors ligne : vos dictées restent sur ce téléphone/)).toBeInTheDocument()
    expect(screen.queryByText('Chargement…')).not.toBeInTheDocument()
    // E07 hors ligne : aucun compteur demandé au serveur (DEC-042).
    expect(GET).not.toHaveBeenCalledWith('/devis/compteurs')
    expect(GET).not.toHaveBeenCalledWith('/clients/compteur')

    await userEvent.click(screen.getByRole('button', { name: 'Nouveau devis' }))
    await userEvent.click(await screen.findByRole('radio', { name: 'Écrit (clavier)' }))
    await userEvent.type(screen.getByLabelText('Description des travaux'), 'Peinture du salon')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByText('En attente d’envoi')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
    expect(await compterCaptures()).toBe(1)
  })

  it('serveur en panne (5xx) : même chose qu’une absence de réseau', async () => {
    refuse(503)
    sessionDejaOuverte()
    ouvrir('/devis/nouveau')
    expect(await screen.findByRole('heading', { name: 'Capture vocale' })).toBeInTheDocument()
  })

  it('les écrans qui ont besoin du serveur le disent et proposent la dictée', async () => {
    sansReseau()
    GET.mockReturnValue(new Promise(() => {}) as never) // requête en suspens, comme sans réseau
    sessionDejaOuverte()
    const { routeur } = ouvrir('/planning')
    expect(await screen.findByRole('heading', { name: 'Indisponible hors ligne' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: 'Mes dictées' }))
    expect(routeur.state.location.pathname).toBe('/devis/dictees')
    expect(await screen.findByText(/le suivi de vos dictées s’affichera au retour du réseau/)).toBeInTheDocument()
    expect(screen.queryByText('Chargement des dictées…')).not.toBeInTheDocument()
  })

  it('sans consentement à la dictée lors de la dernière connexion : pas de dictée', async () => {
    sansReseau()
    sessionDejaOuverte(false)
    ouvrir('/devis/nouveau')
    expect(await screen.findByRole('heading', { name: 'Dictée indisponible' })).toBeInTheDocument()
    expect(screen.queryByRole('heading', { name: 'Capture vocale' })).not.toBeInTheDocument()
  })

  it('aucun compte connu sur ce téléphone : écran de connexion', async () => {
    sansReseau()
    const { routeur } = ouvrir('/accueil')
    await vi.waitFor(() => expect(routeur.state.location.pathname).toBe('/connexion'))
  })

  it('session refusée par le serveur (expirée) : écran de connexion, pas de mode hors ligne', async () => {
    refuse(401)
    sessionDejaOuverte()
    const { routeur } = ouvrir('/accueil')
    await vi.waitFor(() => expect(routeur.state.location.pathname).toBe('/connexion'))
  })

  it('au retour du réseau, la session reprend et les dictées partent', async () => {
    sansReseau()
    sessionDejaOuverte()
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Faite hors ligne' })
    ouvrir('/accueil')
    await screen.findByText(/Hors ligne :/)

    accepte()
    GET.mockImplementation(getParChemin({ '/me': { utilisateur: { prenom: 'Camille' }, entreprise: { nom_commercial: 'Atelier', profil_complet: true } } }) as never)
    POST.mockImplementation(((_chemin: string, options: { bodySerializer: () => FormData }) => {
      const cle = String(options.bodySerializer().get('idempotency_key'))
      return Promise.resolve(reponseApi(202, { id: 'd-1', idempotency_key: cle, statut: 'ENVOYE' }))
    }) as never)
    act(() => {
      window.dispatchEvent(new Event('online'))
    })
    await vi.waitFor(async () => expect(await compterCaptures()).toBe(0))
    expect(screen.queryByText(/Hors ligne :/)).not.toBeInTheDocument()
    expect(POST).toHaveBeenCalledOnce()
  })

  it('serveur revenu sans événement réseau : nouvel essai régulier', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    sansReseau()
    sessionDejaOuverte()
    ouvrir('/accueil')
    await screen.findByText(/Hors ligne :/)
    accepte()
    await act(async () => {
      await vi.advanceTimersByTimeAsync(RELANCE_HORS_LIGNE_MS)
    })
    await vi.waitFor(() => expect(screen.queryByText(/Hors ligne :/)).not.toBeInTheDocument())
  })
})

describe('session connectée', () => {
  it('retient le prénom et l’autorisation de dicter, retrait du consentement compris', async () => {
    accepte()
    GET.mockImplementation(
      getParChemin({
        '/me': { utilisateur: { prenom: 'Camille' }, entreprise: { nom_commercial: 'Atelier', profil_complet: true } },
        '/consentements': [consentement('TRAITEMENT_VOCAL_IA'), ...conditionsSignees],
      }) as never,
    )
    const { queryClient, routeur } = ouvrir('/devis/nouveau')
    await screen.findByRole('heading', { name: 'Capture vocale' })
    await vi.waitFor(() => expect(lireSessionConnue()).toMatchObject({ utilisateur_id: 'u-camille', dictee: true }))

    act(() => queryClient.setQueryData(CLE_CONSENTEMENTS, [consentement('TRAITEMENT_VOCAL_IA', '2026-12-03T10:00:00Z'), ...conditionsSignees]))
    await vi.waitFor(() => expect(lireSessionConnue()?.dictee).toBe(false))

    await act(() => routeur.navigate('/accueil')) // l'accueil lit GET /me
    await vi.waitFor(() => expect(lireSessionConnue()?.prenom).toBe('Camille'))
  })

  it('la déconnexion oublie le compte : plus d’ouverture hors ligne', async () => {
    accepte()
    POST.mockResolvedValue(reponseApi(204, null) as never)
    GET.mockImplementation(getParChemin({ '/me': { utilisateur: { prenom: 'Camille' }, entreprise: { nom_commercial: 'Atelier', profil_complet: true } } }) as never)
    ouvrir('/accueil')
    await userEvent.click(await screen.findByRole('button', { name: 'Menu' }))
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    await vi.waitFor(() => expect(lireSessionConnue()).toBeNull())
  })
})

describe('dictées d’un autre compte', () => {
  it('ne partent jamais sous un autre compte : effacées à sa connexion', async () => {
    definirJeton(MOI)
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Dictée de Camille' })
    definirJeton(jetonDeTest('u-autre', 'e-autre'))
    await synchroniser()
    expect(POST).not.toHaveBeenCalled()
    expect(await compterCaptures()).toBe(0)
  })

  it('faite hors ligne : attribuée au compte retenu sur le téléphone', async () => {
    sessionDejaOuverte()
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Sans jeton' })
    expect((await synchroniser()).size).toBe(0) // pas de jeton : rien ne part
    expect(await compterCaptures()).toBe(1)
    definirJeton(jetonDeTest('u-autre', 'e-autre')) // elle est à Camille, pas à ce compte
    await synchroniser()
    expect(POST).not.toHaveBeenCalled()
    expect(await compterCaptures()).toBe(0)
  })

  it('l’écran de connexion prévient qu’elles seront effacées si un autre compte se connecte', async () => {
    refuse(401)
    sessionDejaOuverte()
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Faite hors ligne' })
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Une autre' })
    ouvrir('/connexion')
    expect(
      await screen.findByText(
        '2 dictées faites hors ligne attendent sur ce téléphone (compte de Camille). Connectez-vous avec ce compte pour les envoyer : si un autre compte se connecte, elles seront effacées.',
      ),
    ).toBeInTheDocument()
  })
})

