import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { getParChemin, rendreApplication, reponseApi } from '../../test/rendu'
import { VERSION_TRAITEMENT_VOCAL } from '../requetes'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const POST = vi.mocked(api.POST)
const GET = vi.mocked(api.GET)

const connecte = { statut: 'connecte' as const }
const moi = { utilisateur: { prenom: 'Camille' }, entreprise: { nom_commercial: 'Atelier', profil_complet: true } }
const consentement = (type: string, version = '2026-11', revoque_le: string | null = null) => ({
  id: `${type}-1`, type_consentement: type, version_document: version, accepte_le: '2026-11-26T09:00:00Z', revoque_le,
})
const signature = [consentement('CGU'), consentement('POLITIQUE_CONFIDENTIALITE')]

beforeEach(() => {
  POST.mockReset()
  GET.mockReset()
})

describe('Accueil — « Nouveau devis »', () => {
  // Régression : avec un consentement déjà donné, le bouton ne menait nulle part (clic sans effet).
  it('ouvre E27 quand la dictée n’est pas autorisée', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': signature }) as never)
    const { routeur } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Nouveau devis' }))
    expect(await screen.findByRole('heading', { name: 'Avant votre première dictée' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/consentement-dictee')
  })

  it('ouvre la dictée, et non E27, quand le consentement est déjà donné', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': [...signature, consentement('TRAITEMENT_VOCAL_IA')] }) as never)
    const { routeur } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Nouveau devis' }))
    expect(await screen.findByRole('heading', { name: 'Dictée vocale' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/nouveau')
    expect(screen.queryByRole('heading', { name: 'Avant votre première dictée' })).not.toBeInTheDocument()
  })
})

describe('E27 — Consentement avant la première dictée', () => {
  it('n’active « Accepter et dicter » qu’une fois la case cochée, enregistre le consentement puis ouvre la dictée', async () => {
    // Comme le serveur : après le POST, GET /consentements renvoie aussi le nouveau consentement.
    let enBase = signature
    GET.mockImplementation(((chemin: string) => getParChemin({ '/me': moi, '/consentements': enBase })(chemin)) as never)
    POST.mockImplementation((() => {
      enBase = [consentement('TRAITEMENT_VOCAL_IA'), ...signature]
      return Promise.resolve(reponseApi(201, enBase[0]))
    }) as never)
    const { routeur } = rendreApplication('/consentement-dictee', connecte)
    const accepter = await screen.findByRole('button', { name: 'Accepter et dicter' })
    expect(accepter).toBeDisabled()
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(accepter)
    expect(await screen.findByRole('heading', { name: 'Dictée vocale' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/nouveau')
    expect(POST).toHaveBeenCalledWith('/consentements', {
      body: { type_consentement: 'TRAITEMENT_VOCAL_IA', version_document: VERSION_TRAITEMENT_VOCAL },
    })
  })

  it('« Refuser » mène à E28 sans rien enregistrer', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': signature }) as never)
    rendreApplication('/consentement-dictee', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Refuser' }))
    expect(await screen.findByRole('heading', { name: 'Continuez sans la voix' })).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
    // Création manuelle (US-16) : les deux accès mènent à E30.
    expect(screen.getByRole('link', { name: /Créer depuis mon catalogue/ })).toHaveAttribute('href', '/devis/catalogue')
    expect(screen.getByRole('button', { name: 'Créer le devis' })).toBeEnabled()
    expect(screen.queryByRole('group', { name: /Bientôt disponible/ })).not.toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Changer d’avis plus tard/ })).toHaveAttribute('href', '/confidentialite')
  })

  it('affiche un état de chargement, jamais un écran vide', () => {
    GET.mockReturnValue(new Promise(() => {}) as never)
    rendreApplication('/consentement-dictee', connecte)
    expect(screen.getByRole('status')).toHaveTextContent('Chargement…')
    expect(screen.getByText('Nouveau devis')).toBeInTheDocument()
  })

  it('affiche l’erreur et permet de réessayer', async () => {
    GET.mockResolvedValueOnce(reponseApi(503, { detail: 'Service indisponible' }) as never)
    GET.mockImplementation(getParChemin({ '/consentements': signature }) as never)
    rendreApplication('/consentement-dictee', connecte)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByRole('heading', { name: 'Avant votre première dictée' })).toBeInTheDocument()
  })

  it('renvoie vers la dictée quand le consentement est déjà actif', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': [...signature, consentement('TRAITEMENT_VOCAL_IA')] }) as never)
    const { routeur } = rendreApplication('/consentement-dictee', connecte)
    expect(await screen.findByRole('heading', { name: 'Dictée vocale' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/nouveau')
  })
})

describe('E29 — Confidentialité et données', () => {
  it('affiche le consentement à la dictée et les documents acceptés', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': [...signature, consentement('TRAITEMENT_VOCAL_IA')] }) as never)
    rendreApplication('/confidentialite', connecte)
    expect(await screen.findByText('Acceptée le 26/11/2026 · version 2026-11')).toBeInTheDocument()
    expect(screen.getByText('Active')).toBeInTheDocument()
    expect(screen.getByText('CGU 2026-11 et confidentialité 2026-11')).toBeInTheDocument()
    // Export, suppression et retrait : pas encore d'API (« Bientôt »).
    expect(screen.getAllByText('Bientôt')).toHaveLength(3)
  })

  it('propose d’autoriser la dictée quand aucun consentement actif n’existe', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': [...signature, consentement('TRAITEMENT_VOCAL_IA', '2026-11', '2026-11-30T10:00:00Z')] }) as never)
    rendreApplication('/confidentialite', connecte)
    expect(await screen.findByText('Non autorisée')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Autoriser' })).toHaveAttribute('href', '/consentement-dictee')
  })

  it('affiche l’erreur de chargement et permet de réessayer', async () => {
    GET.mockResolvedValueOnce(reponseApi(503, { detail: 'Service indisponible' }) as never)
    GET.mockImplementation(getParChemin({ '/consentements': signature }) as never)
    rendreApplication('/confidentialite', connecte)
    expect(await screen.findByRole('alert')).toBeInTheDocument()
    expect(screen.getByText('Indisponible')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByText('Non autorisée')).toBeInTheDocument()
  })

  it('« Autoriser » mène à E27', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': signature }) as never)
    const { routeur } = rendreApplication('/confidentialite', connecte)
    await userEvent.click(await screen.findByRole('link', { name: 'Autoriser' }))
    expect(await screen.findByRole('heading', { name: 'Avant votre première dictée' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/consentement-dictee')
  })
})
