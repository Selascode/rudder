import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { components } from '../../api/schema'
import { getParChemin, rendreApplication, reponseApi } from '../../test/rendu'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const POST = vi.mocked(api.POST)
const GET = vi.mocked(api.GET)
const PATCH = vi.mocked(api.PATCH)

type Entreprise = components['schemas']['EntrepriseOut']
const entrepriseVide = (surcharges: Partial<Entreprise> = {}): Entreprise =>
  ({
    id: 'e1', nom_commercial: null, forme_juridique: null, capital_social: null, siret: null, immatriculation_registre: null,
    numero_tva_intracom: null, adresse_siege: null, email_contact: null, telephone_contact: null, iban_rib: null, logo_url: null,
    soumis_decennale: true, decennale_assureur: null, decennale_assureur_adresse: null, decennale_numero: null, decennale_zone: null,
    regime_tva: null, taux_tva_defaut: null, conditions_paiement_defaut: null, penalites_retard_defaut: null,
    mention_dechets_defaut: null, mediateur_consommation: null, profil_complet: false, statut_abonnement: 'ACTIF',
    created_at: '2026-12-02T00:00:00Z', ...surcharges,
  }) as Entreprise

const avecMoi = (e: Entreprise) =>
  GET.mockImplementation(getParChemin({ '/me': { utilisateur: { prenom: 'Camille' }, entreprise: e }, '/consentements': [] }) as never)
const connecte = { statut: 'connecte' as const }

beforeEach(() => {
  POST.mockReset()
  GET.mockReset()
  PATCH.mockReset()
})

describe('redirection après connexion', () => {
  it('mène à l’onboarding quand le profil est incomplet', async () => {
    POST.mockResolvedValue(reponseApi(200, { access_token: 'jeton', token_type: 'bearer' }) as never)
    avecMoi(entrepriseVide())
    const { routeur } = rendreApplication('/connexion', connecte)
    await userEvent.type(screen.getByLabelText('Email'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'motdepasse-solide-1')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/onboarding/entreprise'))
  })
})

describe('E03 — Identité', () => {
  async function remplir(siret: string) {
    await userEvent.type(await screen.findByLabelText('Nom commercial'), 'Atelier Martin')
    await userEvent.selectOptions(screen.getByLabelText('Forme juridique'), 'EI (dont micro-entreprise)')
    await userEvent.type(screen.getByLabelText('SIRET'), siret)
    await userEvent.type(screen.getByLabelText('Immatriculation (RCS ou RM)'), 'RM 69 732 829 320')
    await userEvent.type(screen.getByLabelText('Adresse du siège'), '12 rue des Lilas, 69003 Lyon')
    await userEvent.type(screen.getByLabelText('Email de contact'), 'contact@atelier.fr')
    await userEvent.type(screen.getByLabelText('Téléphone'), '04 72 00 00 00')
  }

  it('refuse un SIRET dont la clé de contrôle est fausse, sans appeler l’API', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    await remplir('732 829 320 00075')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    expect(await screen.findByText(/SIRET invalide/)).toBeInTheDocument()
    expect(PATCH).not.toHaveBeenCalled()
  })

  it('envoie le SIRET sans espaces, sans capital pour une EI, puis passe à l’assurance', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide()) as never)
    const { routeur } = rendreApplication('/onboarding/entreprise', connecte)
    await remplir('732 829 320 00074')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/onboarding/assurance'))
    expect(PATCH).toHaveBeenCalledWith('/entreprise', {
      body: expect.objectContaining({ siret: '73282932000074', capital_social: null, forme_juridique: 'EI (dont micro-entreprise)' }),
    })
  })

  it('affiche « SIRET déjà utilisé » (409) sous le champ', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(409, { detail: 'Ce SIRET est déjà utilisé' }) as never)
    rendreApplication('/onboarding/entreprise', connecte)
    await remplir('732 829 320 00074')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    expect(await screen.findByText('Ce SIRET est déjà utilisé')).toBeInTheDocument()
    expect(screen.getByLabelText('SIRET')).toHaveAttribute('aria-invalid', 'true')
  })

  it('affiche l’en-tête sur le bandeau bleu nuit (texte clair lisible)', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    const entete = (await screen.findByRole('heading', { name: 'Votre entreprise' })).closest('header')
    expect(entete).toHaveClass('bg-ink', 'text-on-ink')
  })

  it('présente le logo comme « Bientôt » (upload S3 non disponible)', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    expect(await screen.findByText('Ajouter votre logo')).toBeInTheDocument()
    expect(screen.getAllByText('Bientôt').length).toBeGreaterThan(0)
  })
})

describe('E04 — Assurance', () => {
  it('n’envoie que soumis_decennale = false quand la décennale est décochée', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ soumis_decennale: false })) as never)
    const { routeur } = rendreApplication('/onboarding/assurance', connecte)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Décennale' }))
    expect(screen.getByRole('checkbox', { name: 'RC Pro' })).toBeDisabled()
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/onboarding/paiement'))
    expect(PATCH).toHaveBeenCalledWith('/entreprise', { body: { soumis_decennale: false } })
  })

  it('exige les champs du contrat quand la décennale est cochée', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/assurance', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Continuer' }))
    expect((await screen.findAllByText('Champ obligatoire pour la décennale.')).length).toBe(4)
    expect(PATCH).not.toHaveBeenCalled()
  })
})

describe('E05 — Paiement et TVA', () => {
  const IBAN = 'FR76 3000 6000 0112 3456 7890 189'

  it('en franchise, envoie un taux et un n° de TVA nuls (ck_entreprise_franchise)', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ profil_complet: true })) as never)
    const { routeur } = rendreApplication('/onboarding/paiement', connecte)
    await userEvent.click(await screen.findByRole('radio', { name: 'Franchise' }))
    expect(screen.queryByLabelText('N° de TVA intracommunautaire')).not.toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('IBAN'), IBAN)
    expect(screen.getByText('Valide')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/accueil'))
    expect(PATCH).toHaveBeenCalledWith('/entreprise', {
      body: {
        regime_tva: 'FRANCHISE_BASE',
        taux_tva_defaut: null,
        numero_tva_intracom: null,
        conditions_paiement_defaut: 'Paiement à 30 jours',
        iban_rib: 'FR7630006000011234567890189',
      },
    })
  })

  it('envoie un taux personnalisé en texte, jamais en nombre flottant', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ profil_complet: true })) as never)
    rendreApplication('/onboarding/paiement', connecte)
    const groupeTaux = await screen.findByRole('radiogroup', { name: 'Taux de TVA par défaut' })
    await userEvent.click(within(groupeTaux).getByRole('radio', { name: 'Autre' }))
    await userEvent.type(screen.getByLabelText('Taux personnalisé (%)'), '2,1')
    await userEvent.type(screen.getByLabelText('N° de TVA intracommunautaire'), 'fr 12 345678901')
    await userEvent.type(screen.getByLabelText('IBAN'), IBAN)
    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalled())
    expect(PATCH.mock.calls[0]![1]).toEqual({
      body: expect.objectContaining({ regime_tva: 'ASSUJETTI', taux_tva_defaut: '2.1', numero_tva_intracom: 'FR12345678901' }),
    })
  })

  it('indique l’étape à reprendre si le profil reste incomplet', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ regime_tva: 'FRANCHISE_BASE', iban_rib: 'FR76', conditions_paiement_defaut: 'x', soumis_decennale: false })) as never)
    rendreApplication('/onboarding/paiement', connecte)
    await userEvent.click(await screen.findByRole('radio', { name: 'Franchise' }))
    await userEvent.type(screen.getByLabelText('IBAN'), IBAN)
    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    expect(await screen.findByText('Profil encore incomplet : vérifiez l’étape Identité.')).toBeInTheDocument()
  })

  it('présente l’acompte comme « Bientôt », interrupteur désactivé', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/paiement', connecte)
    expect(await screen.findByRole('switch', { name: 'Demander un acompte' })).toBeDisabled()
  })
})
