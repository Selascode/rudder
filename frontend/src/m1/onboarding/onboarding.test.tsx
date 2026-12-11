import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { components } from '../../api/schema'
import { conditionsSignees, getParChemin, rendreApplication, reponseApi } from '../../test/rendu'
import { LOGO_TAILLE_MAX, refusLogo } from '../requetes'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() } }))
const POST = vi.mocked(api.POST)
const GET = vi.mocked(api.GET)
const PATCH = vi.mocked(api.PATCH)
const PUT = vi.mocked(api.PUT)
const DELETE = vi.mocked(api.DELETE)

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
  GET.mockImplementation(getParChemin({ '/me': { utilisateur: { prenom: 'Camille' }, entreprise: e }, '/consentements': conditionsSignees }) as never)
const connecte = { statut: 'connecte' as const }

beforeEach(() => {
  POST.mockReset()
  GET.mockReset()
  PATCH.mockReset()
  PUT.mockReset()
  DELETE.mockReset()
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

  it('propose le remplissage SIRENE depuis le registre officiel', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    expect(await screen.findByRole('button', { name: /Remplir depuis le registre officiel/ })).toBeEnabled()
    // Aucun statut inventé : pas de badge « Vérifié » sur le SIRET.
    expect(screen.queryByText('Vérifié')).not.toBeInTheDocument()
  })

  it('conserve une forme juridique hors liste sans l’effacer et traite « EI » sans capital', async () => {
    avecMoi(entrepriseVide({ forme_juridique: 'SCOP' }))
    rendreApplication('/onboarding/entreprise', connecte)
    const select = await screen.findByLabelText('Forme juridique')
    expect(select).toHaveValue('SCOP')
    expect(screen.getByLabelText(/Capital social/)).toBeInTheDocument()
  })

  it('affiche « EI » sans demander de capital social', async () => {
    avecMoi(entrepriseVide({ forme_juridique: 'EI' }))
    rendreApplication('/onboarding/entreprise', connecte)
    expect(await screen.findByLabelText('Forme juridique')).toHaveValue('EI')
    expect(screen.queryByLabelText(/Capital social/)).not.toBeInTheDocument()
  })
})

describe('E03 — Logo (US-04)', () => {
  const CLE = 'medias/e1/logo/0b6c5f0e-1111-4c2a-9a55-6f1f7d2b1a10.png'
  const png = (octets = 64) => new File([new Uint8Array(octets)], 'logo.png', { type: 'image/png' })
  const avecLogo = (logo: Blob | null) =>
    GET.mockImplementation(
      getParChemin({
        '/me': { utilisateur: { prenom: 'Camille' }, entreprise: entrepriseVide({ logo_url: CLE }) },
        '/consentements': conditionsSignees,
        ...(logo ? { '/entreprise/logo': logo } : {}),
      }) as never,
    )

  it('refuse avant envoi un type ou un poids hors limites', () => {
    expect(refusLogo({ type: 'image/png', size: LOGO_TAILLE_MAX })).toBeNull()
    expect(refusLogo({ type: 'image/jpeg', size: 10 })).toBeNull()
    expect(refusLogo({ type: '', size: 10 })).toBeNull() // type inconnu : l'API tranche sur le contenu
    expect(refusLogo({ type: 'image/png', size: LOGO_TAILLE_MAX + 1 })).toMatch(/2 Mo maximum/)
    expect(refusLogo({ type: 'image/svg+xml', size: 10 })).toMatch(/PNG ou JPG uniquement/)
    expect(refusLogo({ type: 'image/heic', size: 10 })).toMatch(/PNG ou JPG uniquement/)
  })

  it('envoie le fichier choisi en multipart puis affiche l’aperçu, « Remplacer » et « Retirer »', async () => {
    avecMoi(entrepriseVide())
    PUT.mockImplementation((() => {
      avecLogo(new Blob(['png'], { type: 'image/png' }))
      return Promise.resolve(reponseApi(200, entrepriseVide({ logo_url: CLE })))
    }) as never)
    rendreApplication('/onboarding/entreprise', connecte)
    const fichier = png()
    await userEvent.upload(await screen.findByLabelText(/Ajouter votre logo/), fichier)

    await waitFor(() => expect(PUT).toHaveBeenCalledTimes(1))
    expect(PUT).toHaveBeenCalledWith('/entreprise/logo', expect.objectContaining({ bodySerializer: expect.any(Function) }))
    const options: unknown = PUT.mock.calls[0]?.[1]
    const serialiser: unknown = typeof options === 'object' && options !== null ? Reflect.get(options, 'bodySerializer') : null
    const corps: unknown = typeof serialiser === 'function' ? serialiser() : null
    expect(corps instanceof FormData && corps.get('fichier')).toBe(fichier) // le fichier lui-même, pas son nom

    const apercu = await screen.findByRole('img', { name: 'Logo de l’entreprise' })
    expect(apercu.getAttribute('src')).toMatch(/^data:image\/png;base64,/)
    expect(GET).toHaveBeenCalledWith('/entreprise/logo', { parseAs: 'blob' })
    expect(screen.getByLabelText(/Remplacer/)).toHaveAttribute('type', 'file')
    expect(screen.getByRole('button', { name: /Retirer/ })).toBeEnabled()
  })

  it('refuse un fichier trop lourd sans appeler l’API', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    await userEvent.upload(await screen.findByLabelText(/Ajouter votre logo/), png(LOGO_TAILLE_MAX + 1))
    expect(await screen.findByText('Logo trop lourd : 2 Mo maximum.')).toBeInTheDocument()
    expect(PUT).not.toHaveBeenCalled()
  })

  it('refuse un SVG sans appeler l’API, même si le sélecteur le laisse passer', async () => {
    avecMoi(entrepriseVide())
    rendreApplication('/onboarding/entreprise', connecte)
    const svg = new File(['<svg/>'], 'logo.svg', { type: 'image/svg+xml' })
    await userEvent.setup({ applyAccept: false }).upload(await screen.findByLabelText(/Ajouter votre logo/), svg)
    expect(await screen.findByText('Format non pris en charge : PNG ou JPG uniquement.')).toBeInTheDocument()
    expect(PUT).not.toHaveBeenCalled()
  })

  it('affiche le refus de l’API (contenu illisible) et garde la carte d’ajout', async () => {
    avecMoi(entrepriseVide())
    PUT.mockResolvedValue(reponseApi(422, { detail: 'Image illisible : enregistrez-la de nouveau en PNG ou JPG.' }) as never)
    rendreApplication('/onboarding/entreprise', connecte)
    await userEvent.upload(await screen.findByLabelText(/Ajouter votre logo/), png())
    expect(await screen.findByText(/Image illisible/)).toBeInTheDocument()
    expect(screen.getByLabelText(/Ajouter votre logo/)).toBeInTheDocument()
  })

  it('« Retirer » efface le logo du profil et revient à la carte d’ajout', async () => {
    avecLogo(new Blob(['png'], { type: 'image/png' }))
    DELETE.mockResolvedValue(reponseApi(200, entrepriseVide()) as never)
    rendreApplication('/onboarding/entreprise', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Retirer/ }))
    expect(DELETE).toHaveBeenCalledWith('/entreprise/logo')
    expect(await screen.findByLabelText(/Ajouter votre logo/)).toBeInTheDocument()
  })

  it('signale un aperçu indisponible sans masquer « Remplacer » ni « Retirer »', async () => {
    avecLogo(null) // GET /entreprise/logo : 404
    rendreApplication('/onboarding/entreprise', connecte)
    expect(await screen.findByText('Aperçu indisponible pour le moment')).toBeInTheDocument()
    expect(screen.queryByRole('img', { name: 'Logo de l’entreprise' })).not.toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Retirer/ })).toBeInTheDocument()
  })
})

describe('E04 — Assurance', () => {
  it('n’envoie que soumis_decennale = false quand la décennale est décochée et propose RC Pro et Multirisque', async () => {
    avecMoi(entrepriseVide())
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ soumis_decennale: false })) as never)
    const { routeur } = rendreApplication('/onboarding/assurance', connecte)
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Décennale' }))
    expect(screen.getByRole('checkbox', { name: 'RC Pro' })).not.toBeChecked()
    expect(screen.getByRole('checkbox', { name: 'Multirisque' })).not.toBeChecked()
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

  it('garde à l’identique des conditions de paiement en texte libre ; un nombre seul devient « Paiement à N jours »', async () => {
    const LIBRE = 'Paiement à 30 jours à réception de facture'
    avecMoi(entrepriseVide({ regime_tva: 'FRANCHISE_BASE', iban_rib: 'FR7630006000011234567890189', conditions_paiement_defaut: LIBRE }))
    PATCH.mockResolvedValue(reponseApi(200, entrepriseVide({ profil_complet: false })) as never)
    rendreApplication('/onboarding/paiement', connecte)
    const groupe = await screen.findByRole('radiogroup', { name: 'Délai de paiement' })
    expect(within(groupe).getByRole('radio', { name: 'Autre' })).toHaveAttribute('aria-checked', 'true')
    const autre = screen.getByLabelText('Autre délai ou conditions de paiement')
    expect(autre).toHaveValue(LIBRE)
    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalledTimes(1))
    expect(PATCH.mock.calls[0]![1]).toEqual({ body: expect.objectContaining({ conditions_paiement_defaut: LIBRE }) })

    await userEvent.clear(autre)
    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    expect(await screen.findByText('Indiquez un nombre de jours ou vos conditions de paiement.')).toBeInTheDocument()
    expect(PATCH).toHaveBeenCalledTimes(1)
    await userEvent.type(autre, '45')
    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalledTimes(2))
    expect(PATCH.mock.calls[1]![1]).toEqual({ body: expect.objectContaining({ conditions_paiement_defaut: 'Paiement à 45 jours' }) })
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

  it('propose le choix d’acompte par défaut et permet de scanner un RIB pour préremplir l’IBAN', async () => {
    avecMoi(entrepriseVide())
    POST.mockResolvedValue(
      reponseApi(200, {
        iban_rib: 'FR7630006000011234567890189',
        iban_valide: true,
        source: 'simulateur',
      }) as never,
    )
    rendreApplication('/onboarding/paiement', connecte)
    const groupeAcompte = await screen.findByRole('radiogroup', { name: 'Acompte par défaut' })
    expect(within(groupeAcompte).getByRole('radio', { name: '30 %' })).toBeInTheDocument()

    const fichier = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], 'rib.png', { type: 'image/png' })
    await userEvent.upload(screen.getByLabelText(/Scanner un RIB/), fichier)
    expect(await screen.findByText(/IBAN extrait et vérifié/)).toBeInTheDocument()
    expect(screen.getByLabelText('IBAN')).toHaveValue('FR7630006000011234567890189')
  })

  it('permet de scanner une attestation sur E04 et préremplit les champs', async () => {
    avecMoi(entrepriseVide({ soumis_decennale: false }))
    POST.mockResolvedValue(
      reponseApi(200, {
        decennale_assureur: 'SMABTP',
        decennale_assureur_adresse: '8 rue Louis Armand, 75015 Paris',
        decennale_numero: 'DEC-2026-845120',
        decennale_zone: 'France métropolitaine',
        decennale_date_validite: '2027-12-31',
        source: 'simulateur',
      }) as never,
    )
    rendreApplication('/onboarding/assurance', connecte)
    const fichier = new File([new Uint8Array([0x89, 0x50, 0x4e, 0x47])], 'attestation.png', { type: 'image/png' })
    await userEvent.upload(await screen.findByLabelText(/Scanner mon attestation/), fichier)
    expect(await screen.findByText(/Informations préremplies depuis votre document/)).toBeInTheDocument()
    expect(screen.getByLabelText('Assureur')).toHaveValue('SMABTP')
    expect(screen.getByLabelText('N° de contrat')).toHaveValue('DEC-2026-845120')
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
