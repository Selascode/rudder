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
    decennale_date_validite: null, decennale_expiree: false, code_ape: null,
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

  it('envoie le code APE normalisé (saisie Insee « 43.22a »)', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide()) as never)
    rendreApplication('/onboarding/entreprise', connecte)
    await remplir('732 829 320 00074')
    await userEvent.type(screen.getByLabelText('Code APE (facultatif)'), '43.22a')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalledWith('/entreprise', { body: expect.objectContaining({ code_ape: '4322A' }) }))
  })

  it('envoie null quand le code APE (facultatif) est vide', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide()) as never)
    rendreApplication('/onboarding/entreprise', connecte)
    await remplir('732 829 320 00074')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalledWith('/entreprise', { body: expect.objectContaining({ code_ape: null }) }))
  })

  it('refuse un code APE mal formé sans appeler l’API, et préremplit le code enregistré', async () => {
    avecMoi(entrepriseVide({ code_ape: '4321A' }))
    rendreApplication('/onboarding/entreprise', connecte)
    const champ = await screen.findByLabelText('Code APE (facultatif)')
    expect(champ).toHaveValue('4321A')
    await remplir('732 829 320 00074')
    await userEvent.clear(champ)
    await userEvent.type(champ, '4322')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    expect(await screen.findByText('4 chiffres et une lettre (ex. 4322A).')).toBeInTheDocument()
    expect(PATCH).not.toHaveBeenCalled()
  })

  it('affiche l’en-tête sur le bandeau bleu nuit (texte clair lisible)', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    const entete = (await screen.findByRole('heading', { name: 'Votre entreprise' })).closest('header')
    expect(entete).toHaveClass('bg-ink', 'text-on-ink')
  })

  it('présente le logo et le remplissage SIRENE comme « Bientôt » (aucun appel externe)', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    expect(await screen.findByRole('group', { name: 'Ajouter votre logo : Bientôt disponible' })).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getByRole('group', { name: 'Remplissage depuis le registre officiel : Bientôt disponible' })).toBeInTheDocument()
    // Aucun statut inventé : pas de badge « Vérifié » sur le SIRET.
    expect(screen.queryByText('Vérifié')).not.toBeInTheDocument()
  })
})

describe('E04 — Assurance', () => {
  it('n’envoie que soumis_decennale = false quand la décennale est décochée', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ soumis_decennale: false })) as never)
    const { routeur } = rendreApplication('/onboarding/assurance', connecte)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Décennale' }))
    expect(screen.queryByRole('checkbox', { name: 'RC Pro' })).not.toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'RC Pro, multirisque et autres couvertures : Bientôt disponible' })).toHaveAttribute('aria-disabled', 'true')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/onboarding/paiement'))
    expect(PATCH).toHaveBeenCalledWith('/entreprise', { body: { soumis_decennale: false } })
  })

  it('envoie la date de validité saisie, sans alerte quand elle est à venir', async () => {
    avecMoi(entrepriseVide({ decennale_assureur: 'MAAF', decennale_assureur_adresse: 'Niort', decennale_numero: 'DEC-1', decennale_zone: 'France' }))
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide()) as never)
    rendreApplication('/onboarding/assurance', connecte)
    const date = await screen.findByLabelText('Valable jusqu’au (facultatif)')
    await userEvent.type(date, '2999-12-31')
    expect(screen.queryByText(/Attestation expirée/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalledWith('/entreprise', { body: expect.objectContaining({ decennale_date_validite: '2999-12-31' }) }))
  })

  it('alerte sur une attestation expirée sans bloquer l’enregistrement', async () => {
    avecMoi(entrepriseVide({ decennale_assureur: 'MAAF', decennale_assureur_adresse: 'Niort', decennale_numero: 'DEC-1', decennale_zone: 'France', decennale_date_validite: '2020-01-31' }))
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide()) as never)
    const { routeur } = rendreApplication('/onboarding/assurance', connecte)
    expect(await screen.findByText(/Attestation expirée depuis le 31\/01\/2020/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/onboarding/paiement'))
    expect(PATCH).toHaveBeenCalledWith('/entreprise', { body: expect.objectContaining({ decennale_date_validite: '2020-01-31' }) })
  })

  it('envoie null quand la date de validité est vide', async () => {
    avecMoi(entrepriseVide({ decennale_assureur: 'MAAF', decennale_assureur_adresse: 'Niort', decennale_numero: 'DEC-1', decennale_zone: 'France' }))
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide()) as never)
    rendreApplication('/onboarding/assurance', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Continuer' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalledWith('/entreprise', { body: expect.objectContaining({ decennale_date_validite: null }) }))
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
        mediateur_consommation: null,
        penalites_retard_defaut: null,
        mention_dechets_defaut: null,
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

  it('enregistre les mentions légales des devis et revient au récapitulatif d’origine (DEC-033)', async () => {
    avecMoi(entrepriseVide({ regime_tva: 'FRANCHISE_BASE', iban_rib: 'FR7630006000011234567890189', penalites_retard_defaut: 'Ancien texte' }))
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ profil_complet: true })) as never)
    const { routeur } = rendreApplication('/accueil', connecte)
    await routeur.navigate('/onboarding/paiement', { state: { retour: '/devis/d1/recapitulatif' } })
    await userEvent.type(await screen.findByLabelText('Médiateur de la consommation'), 'CM2C, www.cm2c.net')
    await userEvent.clear(screen.getByLabelText('Pénalités de retard'))
    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/recapitulatif'))
    // Champ vidé : null (l'API efface) ; jamais de texte légal rédigé à la place de l'artisan.
    expect(PATCH.mock.calls[0]![1]).toEqual({
      body: expect.objectContaining({ mediateur_consommation: 'CM2C, www.cm2c.net', penalites_retard_defaut: null, mention_dechets_defaut: null }),
    })
  })

  it('ignore un retour qui n’est pas un chemin interne', async () => {
    avecMoi(entrepriseVide({ regime_tva: 'FRANCHISE_BASE', iban_rib: 'FR7630006000011234567890189' }))
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ profil_complet: true })) as never)
    const { routeur } = rendreApplication('/accueil', connecte)
    await routeur.navigate('/onboarding/paiement', { state: { retour: '//exemple.com' } })
    await userEvent.click(await screen.findByRole('button', { name: 'Terminer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/accueil'))
  })

  it('présente l’acompte et le scan de RIB comme « Bientôt », sans interrupteur actif', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/paiement', connecte)
    expect(await screen.findByRole('group', { name: 'Demander un acompte : Bientôt disponible' })).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getByRole('group', { name: 'Scanner un RIB : Bientôt disponible' })).toBeInTheDocument()
    expect(screen.queryByRole('switch', { name: 'Demander un acompte' })).not.toBeInTheDocument()
  })
})

describe('Accueil — attestation décennale', () => {
  it('signale une attestation expirée (indicateur de l’API) avec un lien vers E04', async () => {
    avecMoi(entrepriseVide({ profil_complet: true, decennale_date_validite: '2020-01-31', decennale_expiree: true }))
    rendreApplication('/accueil', connecte)
    expect(await screen.findByText(/Votre attestation décennale a expiré le 31\/01\/2020/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Mettre à jour' })).toHaveAttribute('href', '/onboarding/assurance')
  })

  it('ne signale rien quand l’API indique une attestation valable', async () => {
    avecMoi(entrepriseVide({ profil_complet: true, decennale_date_validite: '2020-01-31', decennale_expiree: false }))
    rendreApplication('/accueil', connecte)
    expect(await screen.findByRole('button', { name: 'Nouveau devis' })).toBeInTheDocument()
    expect(screen.queryByText(/attestation décennale a expiré/)).not.toBeInTheDocument()
  })
})
