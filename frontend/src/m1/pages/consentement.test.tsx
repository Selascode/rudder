import { screen, waitFor } from '@testing-library/react'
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
  it('mène à E27 tant que la dictée n’est pas autorisée', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': signature }) as never)
    const { routeur } = rendreApplication('/accueil', connecte)
    await waitFor(() => expect(screen.getByRole('button', { name: 'Nouveau devis' })).toBeEnabled())
    await userEvent.click(screen.getByRole('button', { name: 'Nouveau devis' }))
    expect(routeur.state.location.pathname).toBe('/consentement-dictee')
  })

  it('ne redemande pas le consentement quand il est actif', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': [...signature, consentement('TRAITEMENT_VOCAL_IA')] }) as never)
    const { routeur } = rendreApplication('/accueil', connecte)
    expect(await screen.findByText(/la capture vocale arrive avec la tranche M2/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Nouveau devis' }))
    expect(routeur.state.location.pathname).toBe('/accueil')
  })
})

describe('E27 — Consentement avant la première dictée', () => {
  it('n’active « Accepter et dicter » qu’une fois la case cochée, puis enregistre le consentement', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': signature }) as never)
    POST.mockResolvedValue(reponseApi(201, consentement('TRAITEMENT_VOCAL_IA')) as never)
    const { routeur } = rendreApplication('/consentement-dictee', connecte)
    const accepter = screen.getByRole('button', { name: 'Accepter et dicter' })
    expect(accepter).toBeDisabled()
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(accepter)
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/accueil'))
    expect(POST).toHaveBeenCalledWith('/consentements', {
      body: { type_consentement: 'TRAITEMENT_VOCAL_IA', version_document: VERSION_TRAITEMENT_VOCAL },
    })
  })

  it('« Refuser » mène à E28 sans rien enregistrer', async () => {
    rendreApplication('/consentement-dictee', connecte)
    await userEvent.click(screen.getByRole('button', { name: 'Refuser' }))
    expect(await screen.findByRole('heading', { name: 'Continuez sans la voix' })).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
    expect(screen.getByRole('button', { name: 'Créer le devis' })).toBeDisabled()
    expect(screen.getByRole('link', { name: /Changer d’avis plus tard/ })).toHaveAttribute('href', '/confidentialite')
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
})
