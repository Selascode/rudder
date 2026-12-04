import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { conditionsSignees, getParChemin, rendreApplication, reponseApi } from '../../test/rendu'
import { cheminDepuis } from './AccepterConditions'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn() } }))
const POST = vi.mocked(api.POST)
const GET = vi.mocked(api.GET)

const connecte = { statut: 'connecte' as const }
const moi = { utilisateur: { prenom: 'Jean' }, entreprise: { nom_commercial: 'Dupont Plomberie', profil_complet: true } }
const cree = (type: string) => ({ id: `${type}-n`, type_consentement: type, version_document: '2026-11', accepte_le: '2026-12-04T09:00:00Z', revoque_le: null })
const corps = (type: string) => ({ body: { type_consentement: type, version_document: '2026-11' } })

/** Base simulée : GET /consentements relit ce que POST a enregistré ; `echecs` : réponses 503 à rendre d'abord. */
function simulerApi(echecs: string[] = []) {
  const enBase: Array<ReturnType<typeof cree>> = []
  const envois: string[] = []
  GET.mockImplementation(((chemin: string) => getParChemin({ '/me': moi, '/consentements': [...enBase] })(chemin)) as never)
  POST.mockImplementation(((_: string, { body }: { body: { type_consentement: string } }) => {
    envois.push(body.type_consentement)
    if (echecs[0] === body.type_consentement) {
      echecs.shift()
      return Promise.resolve(reponseApi(503, { detail: 'Service indisponible' }))
    }
    enBase.unshift(cree(body.type_consentement))
    return Promise.resolve(reponseApi(201, enBase[0]))
  }) as never)
  return envois
}

beforeEach(() => {
  POST.mockReset()
  GET.mockReset()
})

describe('Première connexion d’un compte pilote (US-42, US-47)', () => {
  it('renvoie tout écran vers les conditions tant qu’elles ne sont pas acceptées', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': [] }) as never)
    const { routeur } = rendreApplication('/devis', connecte)
    expect(await screen.findByRole('heading', { name: /Bienvenue\s*sur Rudder/ })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/conditions')
    expect(screen.getByRole('button', { name: 'Accepter et continuer' })).toBeDisabled()
    expect(POST).not.toHaveBeenCalled()
  })

  it('enregistre CGU puis politique, puis reprend l’écran demandé', async () => {
    const envois = simulerApi()
    const { routeur } = rendreApplication('/devis', connecte)
    await userEvent.click(await screen.findByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Accepter et continuer' }))
    await vi.waitFor(() => expect(routeur.state.location.pathname).toBe('/devis'))
    expect(envois).toEqual(['CGU', 'POLITIQUE_CONFIDENTIALITE'])
    expect(POST).toHaveBeenCalledWith('/consentements', corps('CGU'))
    expect(POST).toHaveBeenCalledWith('/consentements', corps('POLITIQUE_CONFIDENTIALITE'))
  })

  it('après un échec partiel, ne renvoie que le consentement manquant', async () => {
    const envois = simulerApi(['POLITIQUE_CONFIDENTIALITE'])
    const { routeur } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Accepter et continuer' }))
    expect(await screen.findByText('Service indisponible')).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/conditions')
    await userEvent.click(screen.getByRole('button', { name: 'Accepter et continuer' }))
    await vi.waitFor(() => expect(routeur.state.location.pathname).toBe('/accueil'))
    expect(envois).toEqual(['CGU', 'POLITIQUE_CONFIDENTIALITE', 'POLITIQUE_CONFIDENTIALITE'])
  })

  it('« Refuser » déconnecte sans rien enregistrer', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': [] }) as never)
    const { session } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Refuser et me déconnecter' }))
    expect(session.deconnecter).toHaveBeenCalled()
    expect(POST).not.toHaveBeenCalled()
  })

  it('conditions déjà acceptées : aucune porte', async () => {
    GET.mockImplementation(getParChemin({ '/me': moi, '/consentements': conditionsSignees }) as never)
    const { routeur } = rendreApplication('/conditions', connecte)
    await vi.waitFor(() => expect(routeur.state.location.pathname).toBe('/accueil'))
  })

  it('ne reprend qu’un chemin interne', () => {
    expect(cheminDepuis({ depuis: '/devis' })).toBe('/devis')
    expect(cheminDepuis({ depuis: 'https://exemple.fr' })).toBeUndefined()
    expect(cheminDepuis({ depuis: 3 })).toBeUndefined()
    expect(cheminDepuis(null)).toBeUndefined()
  })
})

describe('E26 — lien d’invitation (`invitation=1`)', () => {
  it('accueille l’artisan et active son compte', async () => {
    POST.mockResolvedValue(reponseApi(200, { message: 'ok' }) as never)
    rendreApplication('/reinitialisation-mot-de-passe?token=abc&invitation=1')
    expect(screen.getByRole('heading', { name: /Choisissez votre\s*mot de passe/ })).toBeInTheDocument()
    expect(screen.queryByText(/autres sessions seront déconnectées/)).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Nouveau mot de passe'), 'une-phrase-de-passe-solide')
    await userEvent.type(screen.getByLabelText('Confirmer le mot de passe'), 'une-phrase-de-passe-solide')
    await userEvent.click(screen.getByRole('button', { name: 'Activer mon compte' }))
    expect(await screen.findByRole('heading', { name: /Compte\s*activé/ })).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/auth/reset-password', { body: { token: 'abc', nouveau_mot_de_passe: 'une-phrase-de-passe-solide' } })
  })
})
