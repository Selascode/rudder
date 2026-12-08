import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reponseApi } from '../test/rendu'
import { apiBo } from './api/client'
import { detail, metriquesPilote, pilote, rendreBackoffice } from './test/rendu'

vi.mock('./api/client', async (original) => ({
  ...(await original<typeof import('./api/client')>()),
  apiBo: { GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), PUT: vi.fn() },
}))
const GET = vi.mocked(apiBo.GET)
const POST = vi.mocked(apiBo.POST)
const PATCH = vi.mocked(apiBo.PATCH)

interface Options {
  params?: { path?: { entreprise_id?: string }; query?: Record<string, unknown> }
}

/** API simulée : liste, fiches par identifiant, métriques. */
function simuler(liste = [pilote(1), pilote(2, { statut_abonnement: 'SUSPENDU' })], fiches: Record<string, unknown> = {}) {
  GET.mockImplementation(((chemin: string, options?: Options) => {
    if (chemin === '/admin/pilotes') {
      const statut = options?.params?.query?.statut
      return Promise.resolve(reponseApi(200, statut ? liste.filter((p) => p.statut_abonnement === statut) : liste))
    }
    if (chemin === '/admin/pilotes/{entreprise_id}') {
      const id = options?.params?.path?.entreprise_id ?? ''
      return Promise.resolve(id in fiches ? reponseApi(200, fiches[id]) : reponseApi(200, detail(Number(id.split('-')[1]))))
    }
    if (chemin === '/admin/metriques') return Promise.resolve(reponseApi(200, { periode_jours: 30, depuis: '', entreprises_par_statut: {}, utilisateurs: 2, pilotes: [metriquesPilote(1)] }))
    if (chemin === '/admin/notifications') return Promise.resolve(reponseApi(200, { non_lues: 0, notifications: [] }))
    if (chemin === '/admin/signalements') return Promise.resolve(reponseApi(200, []))
    return Promise.resolve(reponseApi(404, { detail: 'Introuvable' }))
  }) as never)
}

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
  PATCH.mockReset()
})

describe('accès au back-office', () => {
  it('sans membre connecté, renvoie vers la connexion puis revient à l’écran demandé', async () => {
    const { routeur } = rendreBackoffice('/journal', { membre: null })
    expect(await screen.findByRole('heading', { name: 'Connexion de l’équipe' })).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/connexion')
    expect(routeur.state.location.state).toEqual({ retour: '/journal' })
    expect(GET).not.toHaveBeenCalled()
  })

  it('connexion : mot de passe et code TOTP, puis ouverture de la session', async () => {
    POST.mockResolvedValue(reponseApi(200, { access_token: 'jeton', token_type: 'bearer', expires_in: 1800 }) as never)
    const { session } = rendreBackoffice('/connexion', { membre: null })
    await userEvent.type(screen.getByLabelText('Email'), 'lea@rudder.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'secret-tres-long')
    await userEvent.type(screen.getByLabelText('Code d’authentification'), '123 456')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    await vi.waitFor(() => expect(session.connecter).toHaveBeenCalledWith('jeton', 1800))
    expect(POST).toHaveBeenCalledWith('/admin/connexion', { body: { email: 'lea@rudder.fr', mot_de_passe: 'secret-tres-long', code_totp: '123 456' } })
  })

  it('connexion refusée : message unique et code à ressaisir', async () => {
    POST.mockResolvedValue(reponseApi(401, { detail: 'Identifiants invalides' }) as never)
    const { session } = rendreBackoffice('/connexion', { membre: null })
    await userEvent.type(screen.getByLabelText('Email'), 'lea@rudder.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'faux')
    await userEvent.type(screen.getByLabelText('Code d’authentification'), '000000')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByText('Email, mot de passe ou code incorrect.')).toBeInTheDocument()
    expect(screen.getByLabelText('Code d’authentification')).toHaveValue('')
    expect(session.connecter).not.toHaveBeenCalled()
  })

  it('code TOTP mal formé : refusé avant tout appel', async () => {
    rendreBackoffice('/connexion', { membre: null })
    await userEvent.type(screen.getByLabelText('Email'), 'lea@rudder.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'x')
    await userEvent.type(screen.getByLabelText('Code d’authentification'), '12')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByText('Code à 6 chiffres de votre application d’authentification.')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('annonce la fin de session imposée', async () => {
    rendreBackoffice('/connexion', { membre: null, expiree: true })
    expect(await screen.findByText('Session expirée : reconnectez-vous.')).toBeInTheDocument()
  })

  it('barre latérale : membre, déconnexion, paramètres et notifications actifs', async () => {
    simuler()
    const { session } = rendreBackoffice('/pilotes')
    expect(await screen.findByText('Léa M.')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Paramètres' })).toHaveAttribute('href', '/parametres')
    expect(screen.getByRole('button', { name: 'Notifications' })).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: 'Se déconnecter' }))
    expect(session.deconnecter).toHaveBeenCalledOnce()
  })
})

describe('B01 — Pilotes', () => {
  it('liste, compteurs et fiche du premier pilote avec son usage sur 30 jours', async () => {
    simuler()
    rendreBackoffice('/pilotes')
    expect(await screen.findByText('2 pilotes · 1 actif · 1 suspendu · 0 clôturé')).toBeInTheDocument()
    const tableau = screen.getByRole('table')
    expect(within(tableau).getAllByText('SIRET 812 345 678 00019')).toHaveLength(2)
    const fiche = screen.getByRole('region', { name: 'Fiche du pilote' })
    expect(await within(fiche).findByRole('heading', { name: 'Entreprise 1' })).toBeInTheDocument()
    expect(within(fiche).getByText('7 vocales · 2 écrites')).toBeInTheDocument()
    expect(within(fiche).getByText('1 · 11 %')).toBeInTheDocument()
    expect(within(fiche).getByText('1 h 30')).toBeInTheDocument()
    expect(within(fiche).getByText('12 prestations')).toBeInTheDocument()
    expect(within(fiche).getByRole('button', { name: /Contacter le pilote/ })).toBeEnabled()
    expect(within(fiche).getByRole('button', { name: /Clôturer et anonymiser/ })).toBeInTheDocument()
  })

  it('clôture et anonymise un pilote avec un motif obligatoire (US-46)', async () => {
    simuler()
    POST.mockResolvedValue(reponseApi(200, { ...pilote(1), statut_abonnement: 'CLOTURE', cloture_le: '2026-12-06T12:00:00Z' }) as never)
    rendreBackoffice('/pilotes?pilote=ent-1')
    await userEvent.click(await screen.findByRole('button', { name: /Clôturer et anonymiser/ }))
    const confirmer = screen.getByRole('button', { name: 'Clôturer définitivement' })
    expect(confirmer).toBeDisabled()
    await userEvent.type(screen.getByLabelText('Motif de clôture (obligatoire, journalisé)'), 'Demande RGPD du pilote')
    expect(confirmer).toBeEnabled()
    await userEvent.click(confirmer)
    await vi.waitFor(() =>
      expect(POST).toHaveBeenCalledWith('/admin/pilotes/{entreprise_id}/cloturer', {
        params: { path: { entreprise_id: 'ent-1' } },
        body: { motif: 'Demande RGPD du pilote' },
      }),
    )
  })

  it('filtre par abonnement côté API et choisit un pilote dans l’URL', async () => {
    simuler()
    const { routeur } = rendreBackoffice('/pilotes')
    await screen.findByText('Entreprise 2')
    await userEvent.click(screen.getByRole('radio', { name: 'Suspendus' }))
    await vi.waitFor(() => expect(GET).toHaveBeenCalledWith('/admin/pilotes', { params: { query: { statut: 'SUSPENDU', recherche: undefined } } }))
    await vi.waitFor(() => expect(screen.queryByText('Entreprise 1', { selector: 'span' })).not.toBeInTheDocument())
    await userEvent.click(screen.getByRole('button', { name: /Entreprise 2/ }))
    expect(routeur.state.location.search).toBe('?pilote=ent-2')
  })

  it('suspend un abonnement avec un motif journalisé', async () => {
    simuler()
    PATCH.mockResolvedValue(reponseApi(200, { entreprise_id: 'ent-1', ancien_statut: 'ACTIF', statut_abonnement: 'SUSPENDU' }) as never)
    rendreBackoffice('/pilotes?pilote=ent-1')
    await userEvent.click(await screen.findByRole('button', { name: /Suspendre l’abonnement/ }))
    await userEvent.type(screen.getByLabelText('Motif interne (facultatif, journalisé)'), 'Facture impayée')
    await userEvent.click(screen.getByRole('button', { name: 'Suspendre' }))
    await vi.waitFor(() =>
      expect(PATCH).toHaveBeenCalledWith('/admin/entreprises/{entreprise_id}/abonnement', {
        params: { path: { entreprise_id: 'ent-1' } },
        body: { statut: 'SUSPENDU', motif: 'Facture impayée' },
      }),
    )
  })

  it('pilote suspendu : réactivation proposée, motif affiché ; refus de l’API lisible', async () => {
    simuler(undefined, {
      'ent-2': detail(2, {
        statut_abonnement: 'SUSPENDU',
        dernier_changement_abonnement: { ancien_statut: 'ACTIF', nouveau_statut: 'SUSPENDU', motif: 'Facture de novembre impayée', par: 'Léa M.', le: '2026-11-28T08:42:00Z' },
      }),
    })
    PATCH.mockResolvedValue(reponseApi(409, { detail: 'L’abonnement est déjà actif' }) as never)
    rendreBackoffice('/pilotes?pilote=ent-2')
    expect(await screen.findByText('« Facture de novembre impayée »')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Réactiver l’abonnement/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Réactiver' }))
    expect(await screen.findByText('L’abonnement est déjà actif')).toBeInTheDocument()
    expect(PATCH).toHaveBeenCalledWith('/admin/entreprises/{entreprise_id}/abonnement', { params: { path: { entreprise_id: 'ent-2' } }, body: { statut: 'ACTIF', motif: null } })
  })

  it('compte en attente d’activation : renvoi de l’invitation', async () => {
    simuler([pilote(1, { en_attente_activation: true })], { 'ent-1': detail(1, { en_attente_activation: true }) })
    POST.mockResolvedValue(reponseApi(200, { invitation_envoyee_a: 'pilote1@exemple.fr' }) as never)
    rendreBackoffice('/pilotes')
    expect(await screen.findByText('Invitation en attente')).toBeInTheDocument()
    await userEvent.click(await screen.findByRole('button', { name: /Renvoyer l’invitation/ }))
    expect(await screen.findByText('Invitation renvoyée à pilote1@exemple.fr.')).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/admin/pilotes/{entreprise_id}/invitation', { params: { path: { entreprise_id: 'ent-1' } } })
  })

  it('compte clôturé : aucune action sur l’abonnement', async () => {
    simuler([pilote(3, { statut_abonnement: 'CLOTURE' })], { 'ent-3': detail(3, { statut_abonnement: 'CLOTURE' }) })
    rendreBackoffice('/pilotes')
    expect(await screen.findByText('Compte clôturé et anonymisé : aucune action possible.')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Suspendre|Réactiver/ })).not.toBeInTheDocument()
    expect(screen.getByText('Indicateurs indisponibles pour ce pilote.')).toBeInTheDocument()
  })
})
