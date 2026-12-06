import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import type { components } from '../../api/schema'
import type { Prestation } from '../../m3/catalogue'
import type { Client, FicheClient } from '../../m4/clients'
import { conditionsSignees, reponseApi, rendreApplication } from '../../test/rendu'
import type { Devis, Ligne, ResumeDevis } from '../devis'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() } }))
const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const PATCH = vi.mocked(api.PATCH)
const DELETE = vi.mocked(api.DELETE)
const connecte = { statut: 'connecte' as const }

type Entreprise = components['schemas']['EntrepriseOut']
const entreprise = (surcharges: Partial<Entreprise> = {}): Entreprise => ({
  id: 'e1', nom_commercial: 'Studio Lemoine', forme_juridique: 'SARL', capital_social: null, siret: '73282932000074', immatriculation_registre: 'RCS Lyon',
  numero_tva_intracom: 'FR12345678901', adresse_siege: '1 rue A, Lyon', email_contact: 'a@b.fr', telephone_contact: '0600000000', iban_rib: 'FR76', logo_url: null,
  soumis_decennale: true, decennale_assureur: 'X', decennale_assureur_adresse: 'Y', decennale_numero: 'Z', decennale_zone: 'France',
  decennale_date_validite: '2030-01-01', decennale_expiree: false, code_ape: null,
  regime_tva: 'ASSUJETTI', taux_tva_defaut: '20.00', conditions_paiement_defaut: 'À réception', penalites_retard_defaut: null,
  mention_dechets_defaut: null, mediateur_consommation: null, profil_complet: true, statut_abonnement: 'ACTIF',
  created_at: '2026-11-01T00:00:00Z', ...surcharges,
})

const ligne = (surcharges: Partial<Ligne>): Ligne => ({
  id: 'l1', ordre: 1, prestation_catalogue_id: null, designation: 'Terrassement', type_ligne: 'MAIN_OEUVRE', unite: 'M3',
  quantite: '10.00', prix_unitaire_ht: '120.00', prix_a_renseigner: false, taux_tva: '20.00', remise: null,
  faible_confiance_ia: false, total_ligne_ht: '1200.00', ...surcharges,
})
const LIGNES = [
  ligne({}),
  ligne({ id: 'l2', ordre: 2, designation: 'Béton armé', type_ligne: 'FOURNITURE', quantite: '1.00', prix_unitaire_ht: null, prix_a_renseigner: true, total_ligne_ht: '0.00' }),
  ligne({ id: 'l3', ordre: 3, prestation_catalogue_id: 'p9', designation: 'Évacuation des gravats', type_ligne: 'FORFAIT', unite: 'FORFAIT', quantite: '1.00', prix_unitaire_ht: '350.00', taux_tva: '10.00', total_ligne_ht: '350.00' }),
]

const devisDe = (surcharges: Partial<Devis> = {}): Devis => ({
  id: 'd1', dossier_id: 'dos1', numero: null, numero_dossier: null, numero_version: 1, statut: 'BROUILLON', mode_creation: 'MANUEL',
  objet: 'Salle de bain', client_id: 'c1', client_nom: 'Jean Martin',
  // Totaux volontairement incohérents avec les lignes : l'écran affiche ceux du serveur, sans recalcul (RG_03).
  total_ht: '1550.00', total_ttc: '9999.99', created_at: '2026-11-20T09:00:00Z',
  valide_le: null, envoye_le: null, reponse_client_le: null, archive_le: null, chantier_id: null, chantier_libelle: null,
  date_emission: null, duree_validite_jours: 30, date_validite: null, delai_intervention: null, conditions_paiement: null,
  penalites_retard: null, mention_dechets: null, remise_globale: null, sous_total_ht: '1550.00', remise_globale_ht: '0.00', total_tva: '275.00',
  lignes: LIGNES,
  totaux_tva: [{ taux_tva: '10.00', base_ht: '350.00', montant_tva: '35.00' }, { taux_tva: '20.00', base_ht: '1200.00', montant_tva: '240.00' }],
  versions: [{ id: 'd1', numero_version: 1, statut: 'BROUILLON', archive_le: null }],
  blocages_validation: [], snapshot_legal: null, demande_source_id: null, notes: [], oublis_possibles: [], ...surcharges,
})
const valide = devisDe({ statut: 'VALIDE', numero: 'D-2026-001', numero_dossier: 'D-2026-001', valide_le: '2026-11-21T10:00:00Z', lignes: [LIGNES[0]!], versions: [{ id: 'd1', numero_version: 1, statut: 'VALIDE', archive_le: null }] })

const prestation = (surcharges: Partial<Prestation>): Prestation => ({
  id: 'p1', designation: 'Pose de faïence murale', type_ligne: 'MAIN_OEUVRE', unite: 'M2', prix_unitaire_ht: '45.00', actif: true,
  prix_a_confirmer: false, metier: null, alias: [], created_at: '2026-11-01T00:00:00Z', ...surcharges,
})

const client = (surcharges: Partial<Client>): Client => ({
  id: 'c1', nom_ou_raison_sociale: 'Jean Martin', type_client: 'PARTICULIER', siret: null, email: null, telephone: null,
  adresse_facturation: '12 rue des Lilas, 69003 Lyon', actif: true, nb_devis_en_cours: 0, created_at: '2026-11-15T10:00:00Z', ...surcharges,
})
const fiche = (surcharges: Partial<FicheClient> = {}): FicheClient => ({ ...client({}), chantiers: [], devis: [], pieces: [], ...surcharges })

const resume = (d: Devis): ResumeDevis => ({
  id: d.id, dossier_id: d.dossier_id, numero: d.numero, numero_dossier: d.numero_dossier, numero_version: d.numero_version, statut: d.statut,
  mode_creation: d.mode_creation, objet: d.objet, client_id: d.client_id, client_nom: d.client_nom, total_ht: d.total_ht, total_ttc: d.total_ttc,
  created_at: d.created_at, valide_le: d.valide_le, envoye_le: d.envoye_le, reponse_client_le: d.reponse_client_le, archive_le: d.archive_le,
})

/** Réponses GET par chemin (gabarit openapi-fetch) ; `devis` peut changer en cours de test. */
type DemandeDetail = components['schemas']['DemandeDetail']
const dictee = (surcharges: Partial<DemandeDetail> = {}): DemandeDetail => ({
  id: 'dem1', idempotency_key: 'k1', type_source: 'VOCAL', statut: 'PRET', nb_tentatives: 0, erreur_message: null,
  created_at: '2026-11-20T08:55:00Z', updated_at: '2026-11-20T09:00:00Z', devis_id: 'd1', texte: 'Salle de bain pour M. Garnier…',
  duree_secondes: 12, audio_disponible: true, client_cite: 'M. Garnier', type_client_cite: 'PARTICULIER',
  adresse_citee: '12 rue des Lilas, Nantes', signalements: [], ...surcharges,
})

function simulerApi({ devis = devisDe(), ent = entreprise(), prestations = [] as Prestation[], clients = [] as Client[], ficheClient = fiche(), demande = dictee() } = {}) {
  const etat = { devis }
  GET.mockImplementation(((chemin: string) => {
    const reponses: Record<string, unknown> = {
      '/me': { utilisateur: { prenom: 'Camille' }, entreprise: ent },
      '/consentements': conditionsSignees,
      '/devis': [resume(etat.devis)],
      '/devis/{devis_id}': etat.devis,
      '/prestations': prestations,
      '/clients': clients,
      '/clients/{client_id}': ficheClient,
      '/demandes/{demande_id}': demande,
    }
    return Promise.resolve(chemin in reponses ? reponseApi(200, reponses[chemin]) : reponseApi(404, { detail: 'Introuvable' }))
  }) as never)
  return etat
}

const chemin = (d: string) => ({ params: { path: { devis_id: d } } })

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
  PATCH.mockReset()
  DELETE.mockReset()
})

describe('E30 — nouveau devis depuis le catalogue (US-16)', () => {
  it('crée le brouillon avec les prestations choisies, quantités en texte', async () => {
    simulerApi({ prestations: [prestation({}), prestation({ id: 'p2', designation: 'Carrelage 60×60', type_ligne: 'FOURNITURE', prix_unitaire_ht: null })] })
    POST.mockResolvedValue(reponseApi(201, devisDe()) as never)
    const { routeur } = rendreApplication('/devis/catalogue', connecte)
    const continuer = await screen.findByRole('button', { name: /Continuer \(0 ligne\)/ })
    expect(continuer).toBeDisabled()
    // Prix absent : jamais inventé (RG_02).
    expect(await screen.findByText('Prix à renseigner · Fourniture')).toBeInTheDocument()
    expect(screen.getByText('45,00 € HT / m² · Main-d’œuvre')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('checkbox', { name: /Pose de faïence murale/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: /Carrelage 60×60/ }))
    await userEvent.click(screen.getByRole('button', { name: /Continuer \(2 lignes\)/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(POST).toHaveBeenCalledWith('/devis', { body: { client_id: null, lignes: [{ prestation_id: 'p1', quantite: '1' }, { prestation_id: 'p2', quantite: '1' }] } })
  })

  it('depuis une fiche client, crée le devis pour ce client ; « ligne libre » ouvre une ligne vide', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(201, devisDe()) as never)
    const { routeur } = rendreApplication('/devis/catalogue?client=c1', connecte)
    expect(await screen.findByText(/Votre catalogue est vide/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Ajouter une ligne libre/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/lignes/nouvelle'))
    expect(POST).toHaveBeenCalledWith('/devis', { body: { client_id: 'c1', lignes: [] } })
  })

  it('complète un devis existant, une ligne après l’autre', async () => {
    simulerApi({ prestations: [prestation({}), prestation({ id: 'p2', designation: 'Plinthes' })] })
    POST.mockResolvedValue(reponseApi(201, devisDe()) as never)
    const { routeur } = rendreApplication('/devis/d1/catalogue', connecte)
    await userEvent.click(await screen.findByRole('checkbox', { name: /Plinthes/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: /Pose de faïence/ }))
    await userEvent.click(screen.getByRole('button', { name: /Continuer/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(POST.mock.calls).toEqual([
      ['/devis/{devis_id}/lignes', { ...chemin('d1'), body: { prestation_id: 'p2', quantite: '1' } }],
      ['/devis/{devis_id}/lignes', { ...chemin('d1'), body: { prestation_id: 'p1', quantite: '1' } }],
    ])
  })
})

describe('E10 — révision du devis', () => {
  it('affiche les lignes, les prix à renseigner et le total TTC du serveur', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/devis/d1', connecte)
    expect(await screen.findByText('Salle de bain — Jean Martin')).toBeInTheDocument()
    expect(screen.getByText('Brouillon · N° attribué à la validation')).toBeInTheDocument()
    expect(screen.getByText('9 999,99 €')).toBeInTheDocument() // jamais recalculé (RG_03)
    const beton = screen.getByRole('link', { name: 'Modifier la ligne Béton armé' })
    expect(beton).toHaveAttribute('href', '/devis/d1/lignes/l2')
    expect(within(beton).getAllByText(/à renseigner/i)).toHaveLength(2) // badge et PU HT
    expect(screen.getByRole('link', { name: /Ajouter une ligne ou depuis le catalogue/ })).toHaveAttribute('href', '/devis/d1/catalogue')
    expect(screen.getByRole('link', { name: /Client : Jean Martin/ })).toHaveAttribute('href', '/devis/d1/client')
    await userEvent.click(screen.getByRole('button', { name: /Récapitulatif/ }))
    expect(routeur.state.location.pathname).toBe('/devis/d1/recapitulatif')
  })

  it('affiche les remarques de la dictée comme note interne (DEC-050)', async () => {
    simulerApi({ devis: devisDe({ notes: [{ id: 'n1', texte: 'Accès par la cour, prévoir une bâche.', created_at: '2026-11-20T09:00:00Z' }] }) })
    rendreApplication('/devis/d1', connecte)
    expect(await screen.findByText('Accès par la cour, prévoir une bâche.')).toBeInTheDocument()
    expect(screen.getByText(/n’apparaît pas sur le devis envoyé au client/)).toBeInTheDocument()
  })

  it('supprime un brouillon après confirmation seulement', async () => {
    simulerApi()
    DELETE.mockResolvedValue(reponseApi(204, undefined) as never)
    const { routeur } = rendreApplication('/devis/d1', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Plus d’actions' }))
    await userEvent.click(screen.getByRole('menuitem', { name: 'Supprimer le brouillon' }))
    expect(DELETE).not.toHaveBeenCalled()
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Supprimer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis'))
    expect(DELETE).toHaveBeenCalledWith('/devis/{devis_id}', chemin('d1'))
  })

  it('validé : lecture seule, aperçu et envoi, nouvelle version (RG_05)', async () => {
    simulerApi({ devis: valide })
    POST.mockResolvedValue(reponseApi(201, devisDe({ id: 'd2', numero_version: 2 })) as never)
    const { routeur } = rendreApplication('/devis/d1', connecte)
    expect(await screen.findByText(/il ne se modifie plus/)).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Modifier la ligne/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Ajouter une ligne/ })).not.toBeInTheDocument()
    expect(screen.getByText('Validé · D-2026-001')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Aperçu et envoi/ })).toBeEnabled()
    await userEvent.click(screen.getByRole('button', { name: /Nouvelle version/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d2'))
    expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/nouvelle-version', chemin('d1'))
  })

  it('envoyé : enregistre la réponse du client puis ouvre le suivi (US-18)', async () => {
    simulerApi({ devis: devisDe({ ...valide, statut: 'ENVOYE', envoye_le: '2026-11-22T10:00:00Z' }) })
    POST.mockResolvedValue(reponseApi(200, devisDe({ ...valide, statut: 'ACCEPTE' })) as never)
    const { routeur } = rendreApplication('/devis/d1', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Accepté' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/retour'))
    expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/accepter', chemin('d1'))
  })
})

describe('E10 bis — ligne du devis (US-13, US-17)', () => {
  it('complète un prix « À renseigner » en texte et l’enregistre au catalogue', async () => {
    simulerApi()
    PATCH.mockResolvedValue(reponseApi(200, devisDe()) as never)
    POST.mockResolvedValue(reponseApi(201, devisDe()) as never)
    const { routeur } = rendreApplication('/devis/d1/lignes/l2', connecte)
    expect(await screen.findByText(/Rudder n’invente jamais de prix/)).toBeInTheDocument()
    expect(screen.getByText('Ligne 2 sur 3')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Prix unitaire HT'), '185,5')
    expect(screen.queryByText(/Rudder n’invente jamais de prix/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Augmenter la quantité' }))
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Taux de TVA' })).getByRole('radio', { name: /^10\s%$/ }))
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Remise de la ligne' })).getByRole('radio', { name: '%' }))
    await userEvent.type(screen.getByLabelText('Remise (%)'), '10')
    expect(screen.getByText('Calculé à l’enregistrement')).toBeInTheDocument() // pas de calcul local (RG_03)
    await userEvent.click(screen.getByLabelText('Enregistrer ce prix dans mon catalogue'))
    await userEvent.click(screen.getByRole('button', { name: /Valider la ligne/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(PATCH).toHaveBeenCalledWith('/devis/{devis_id}/lignes/{ligne_id}', {
      params: { path: { devis_id: 'd1', ligne_id: 'l2' } },
      body: { designation: 'Béton armé', type_ligne: 'FOURNITURE', unite: 'M3', quantite: '2', prix_unitaire_ht: '185.5', taux_tva: '10', remise: { type: 'POURCENTAGE', valeur: '10' } },
    })
    expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/lignes/{ligne_id}/catalogue', { params: { path: { devis_id: 'd1', ligne_id: 'l2' } } })
  })

  it('ligne libre : prix laissé vide envoyé à null, taux par défaut du profil', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(201, devisDe()) as never)
    rendreApplication('/devis/d1/lignes/nouvelle', connecte)
    await userEvent.type(await screen.findByLabelText('Désignation'), 'Protection des sols')
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Type de ligne' })).getByRole('radio', { name: 'Forfait' }))
    await userEvent.selectOptions(screen.getByLabelText('Unité'), 'FORFAIT')
    expect(screen.queryByLabelText('Enregistrer ce prix dans mon catalogue')).not.toBeChecked()
    await userEvent.click(screen.getByRole('button', { name: /Valider la ligne/ }))
    await waitFor(() => expect(POST).toHaveBeenCalled())
    expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/lignes', {
      ...chemin('d1'),
      body: { designation: 'Protection des sols', type_ligne: 'FORFAIT', unite: 'FORFAIT', quantite: '1', prix_unitaire_ht: null, taux_tva: '20', remise: null },
    })
  })

  it('franchise en base : aucun choix de TVA, taux à 0 (art. 293 B)', async () => {
    simulerApi({ ent: entreprise({ regime_tva: 'FRANCHISE_BASE', taux_tva_defaut: null }) })
    PATCH.mockResolvedValue(reponseApi(200, devisDe()) as never)
    rendreApplication('/devis/d1/lignes/l1', connecte)
    expect(await screen.findByText(/TVA non applicable, art\. 293 B du CGI/)).toBeInTheDocument()
    expect(screen.queryByRole('radiogroup', { name: 'Taux de TVA' })).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Valider la ligne/ }))
    await waitFor(() => expect(PATCH).toHaveBeenCalled())
    expect(PATCH.mock.calls[0]![1]).toMatchObject({ body: { taux_tva: '0' } }) // ligne à 20 % ramenée à 0
  })

  it('refus du catalogue : la ligne reste enregistrée, l’avertissement s’affiche sur le devis', async () => {
    simulerApi()
    PATCH.mockResolvedValue(reponseApi(200, devisDe()) as never)
    POST.mockResolvedValue(reponseApi(409, { detail: 'Une prestation active porte déjà cette désignation.' }) as never)
    const { routeur } = rendreApplication('/devis/d1/lignes/l2', connecte)
    await userEvent.type(await screen.findByLabelText('Prix unitaire HT'), '185')
    await userEvent.click(screen.getByLabelText('Enregistrer ce prix dans mon catalogue'))
    await userEvent.click(screen.getByRole('button', { name: /Valider la ligne/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(await screen.findByText('Ligne enregistrée, mais pas ajoutée au catalogue : Une prestation active porte déjà cette désignation.')).toBeInTheDocument()
  })

  it('place une erreur 422 de l’API sous le champ concerné', async () => {
    simulerApi()
    PATCH.mockResolvedValue(reponseApi(422, { detail: [{ loc: ['body', 'prix_unitaire_ht'], msg: 'Montant trop élevé' }] }) as never)
    const { routeur } = rendreApplication('/devis/d1/lignes/l1', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Valider la ligne/ }))
    expect(await screen.findByText('Montant trop élevé')).toBeInTheDocument()
    expect(screen.getByLabelText('Prix unitaire HT')).toHaveAttribute('aria-invalid', 'true')
    expect(routeur.state.location.pathname).toBe('/devis/d1/lignes/l1')
  })

  it('supprime une ligne après confirmation', async () => {
    simulerApi()
    DELETE.mockResolvedValue(reponseApi(200, devisDe()) as never)
    const { routeur } = rendreApplication('/devis/d1/lignes/l3', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Supprimer la ligne' }))
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Supprimer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(DELETE).toHaveBeenCalledWith('/devis/{devis_id}/lignes/{ligne_id}', { params: { path: { devis_id: 'd1', ligne_id: 'l3' } } })
  })
})

describe('E11 — récapitulatif et validation (US-14, RG_01)', () => {
  const MEDIATEUR = 'Client particulier : ajoutez le médiateur de la consommation au profil de l\'entreprise.'

  it('affiche les totaux du serveur, la TVA par taux et chaque blocage avec sa correction', async () => {
    simulerApi({ devis: devisDe({ blocages_validation: [MEDIATEUR, '1 prix « À renseigner » à compléter (RG_02).'] }) })
    const { routeur } = rendreApplication('/devis/d1/recapitulatif', connecte)
    expect(await screen.findByText('TVA 20 % sur 1 200,00 €')).toBeInTheDocument()
    expect(screen.getByText('TVA 10 % sur 350,00 €')).toBeInTheDocument()
    expect(screen.getByText('9 999,99 €')).toBeInTheDocument()
    expect(screen.getByText('Béton armé non compté : prix manquant')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Acompte demandé : Bientôt disponible' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Valider le devis/ })).toBeDisabled()
    expect(screen.getByRole('link', { name: /1 prix « À renseigner »/ })).toHaveAttribute('href', '/devis/d1/lignes/l2')
    await userEvent.click(screen.getByRole('link', { name: /médiateur de la consommation/ }))
    expect(routeur.state.location.pathname).toBe('/onboarding/paiement')
    expect(routeur.state.location.state).toEqual({ retour: '/devis/d1/recapitulatif' })
  })

  it('valide sur un geste explicite et annonce le numéro attribué', async () => {
    const etat = simulerApi()
    POST.mockImplementation((() => {
      etat.devis = valide
      return Promise.resolve(reponseApi(200, valide))
    }) as never)
    const { routeur } = rendreApplication('/devis/d1/recapitulatif', connecte)
    expect(await screen.findByText('Tout est prêt : le devis peut être validé.')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled() // jamais de validation automatique (RG_01)
    await userEvent.click(screen.getByRole('button', { name: /Valider le devis/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/valider', chemin('d1'))
    expect(await screen.findByText(/Devis validé : n° D-2026-001/)).toBeInTheDocument()
  })

  it('affiche le refus de l’API sans quitter l’écran', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(409, { detail: 'Abonnement suspendu : contactez Rudder pour le réactiver.' }) as never)
    rendreApplication('/devis/d1/recapitulatif', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Valider le devis/ }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Abonnement suspendu')
  })

  it('envoie la remise globale en texte', async () => {
    simulerApi()
    PATCH.mockResolvedValue(reponseApi(200, devisDe()) as never)
    rendreApplication('/devis/d1/recapitulatif', connecte)
    await userEvent.click(within(await screen.findByRole('radiogroup', { name: 'Remise globale' })).getByRole('radio', { name: '€ HT' }))
    await userEvent.type(screen.getByLabelText('Remise globale (€ HT)'), '50,5')
    await userEvent.click(screen.getByRole('button', { name: 'Appliquer la remise' }))
    await waitFor(() => expect(PATCH).toHaveBeenCalledWith('/devis/{devis_id}', { ...chemin('d1'), body: { remise_globale: { type: 'MONTANT', valeur: '50.5' } } }))
  })
})

describe('conditions du devis (DEC-045)', () => {
  const PENALITES = 'Taux BCE + 10 points ; indemnité forfaitaire de 40 €'
  const carte = async () => {
    const section = (await screen.findByRole('heading', { name: 'Conditions du devis' })).closest('section')
    if (!section) throw new Error('Carte « Conditions du devis » introuvable')
    return within(section)
  }

  it('E11 : résume les conditions, reprises du profil faute de valeur propre, puis ouvre la page', async () => {
    simulerApi({ devis: devisDe({ mention_dechets: 'Gravats repris par l’entreprise' }) })
    const { routeur } = rendreApplication('/devis/d1/recapitulatif', connecte)
    const c = await carte()
    expect(c.getByText('30 jours')).toBeInTheDocument()
    expect(c.getByText('Non précisé')).toBeInTheDocument()
    expect(await c.findByText('À réception')).toBeInTheDocument() // profil, une fois chargé
    expect(c.getAllByText('Profil')).toHaveLength(1)
    expect(c.getByText('Aucune')).toBeInTheDocument() // pénalités : ni devis ni profil
    expect(c.getByText('Gravats repris par l’entreprise')).toBeInTheDocument()
    await userEvent.click(c.getByRole('link', { name: /Modifier les conditions/ }))
    expect(routeur.state.location.pathname).toBe('/devis/d1/conditions')
    expect(routeur.state.location.state).toEqual({ retour: '/devis/d1/recapitulatif' })
  })

  it('enregistre en un PATCH : texte propre, `null` pour reprendre le profil, puis revient au récapitulatif', async () => {
    simulerApi({ devis: devisDe({ mention_dechets: 'Gravats repris' }), ent: entreprise({ penalites_retard_defaut: PENALITES }) })
    PATCH.mockResolvedValue(reponseApi(200, devisDe()) as never)
    const { routeur } = rendreApplication('/devis/d1/recapitulatif', connecte)
    await userEvent.click((await carte()).getByRole('link', { name: /Modifier les conditions/ }))

    const duree = await screen.findByLabelText('Durée de validité (jours)')
    expect(duree).toHaveValue('30')
    expect(screen.getByText('À réception')).toBeInTheDocument() // valeur du profil affichée
    expect(screen.getByLabelText('Gestion des déchets de ce devis')).toHaveValue('Gravats repris')
    await userEvent.clear(duree)
    await userEvent.type(duree, '45')
    await userEvent.type(screen.getByLabelText('Délai d’intervention'), '  Sous 3 semaines ')
    // Pénalités : « Propre à ce devis » part du texte du profil.
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Pénalités de retard' })).getByRole('radio', { name: 'Propre à ce devis' }))
    const penalites = screen.getByLabelText('Pénalités de retard de ce devis')
    expect(penalites).toHaveValue(PENALITES)
    await userEvent.type(penalites, ' majoré')
    // Déchets : retour au profil.
    await userEvent.click(within(screen.getByRole('radiogroup', { name: 'Gestion des déchets' })).getByRole('radio', { name: 'Valeur du profil' }))
    expect(screen.getByText('Aucune dans le profil : rien ne sera imprimé.')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Enregistrer/ }))

    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/recapitulatif'))
    expect(PATCH).toHaveBeenCalledWith('/devis/{devis_id}', {
      ...chemin('d1'),
      body: {
        duree_validite_jours: 45,
        delai_intervention: 'Sous 3 semaines',
        conditions_paiement: null,
        penalites_retard: `${PENALITES} majoré`,
        mention_dechets: null,
      },
    })
  })

  it('refuse une durée hors bornes et un texte propre vide, sans appel à l’API', async () => {
    simulerApi({ devis: devisDe({ conditions_paiement: 'Paiement à 15 jours' }) })
    rendreApplication('/devis/d1/recapitulatif', connecte)
    await userEvent.click((await carte()).getByRole('link', { name: /Modifier les conditions/ }))
    const duree = await screen.findByLabelText('Durée de validité (jours)')
    await userEvent.clear(duree)
    await userEvent.type(duree, '366')
    await userEvent.clear(screen.getByLabelText('Conditions de paiement de ce devis'))
    await userEvent.click(screen.getByRole('button', { name: /Enregistrer/ }))
    expect(await screen.findByText('Nombre de jours entre 1 et 365.')).toBeInTheDocument()
    expect(screen.getByText('Saisissez le texte, ou reprenez la valeur du profil.')).toBeInTheDocument()
    await userEvent.clear(duree)
    await userEvent.type(duree, '0')
    await userEvent.click(screen.getByRole('button', { name: /Enregistrer/ }))
    expect(await screen.findByText('Nombre de jours entre 1 et 365.')).toBeInTheDocument()
    expect(PATCH).not.toHaveBeenCalled()
  })

  it('place une erreur 422 de l’API sous le champ concerné', async () => {
    simulerApi()
    PATCH.mockResolvedValue(reponseApi(422, { detail: [{ loc: ['body', 'delai_intervention'], msg: 'Texte trop long', type: 'string_too_long' }] }) as never)
    const { routeur } = rendreApplication('/devis/d1/recapitulatif', connecte)
    await userEvent.click((await carte()).getByRole('link', { name: /Modifier les conditions/ }))
    await userEvent.type(await screen.findByLabelText('Délai d’intervention'), 'Sous 8 jours')
    await userEvent.click(screen.getByRole('button', { name: /Enregistrer/ }))
    expect(await screen.findByText('Texte trop long')).toBeInTheDocument()
    expect(routeur.state.location.pathname).toBe('/devis/d1/conditions')
  })

  it('devis validé : conditions figées en lecture seule, page de modification inaccessible (RG_05)', async () => {
    simulerApi({
      devis: devisDe({ ...valide, duree_validite_jours: 45, date_emission: '2026-11-21', date_validite: '2027-01-05', conditions_paiement: 'Paiement à 15 jours', mention_dechets: null }),
      ent: entreprise({ mention_dechets_defaut: 'Changé après la validation' }),
    })
    const { routeur } = rendreApplication('/devis/d1', connecte)
    const c = await carte()
    expect(c.getByText('45 jours, jusqu’au 05/01/2027')).toBeInTheDocument()
    expect(c.getByText('Paiement à 15 jours')).toBeInTheDocument()
    expect(c.queryByText('Changé après la validation')).not.toBeInTheDocument()
    expect(c.queryByText('Profil')).not.toBeInTheDocument()
    expect(c.queryByRole('link', { name: /Modifier les conditions/ })).not.toBeInTheDocument()
    await routeur.navigate('/devis/d1/conditions')
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
  })
})

describe('E10 bis 1 et 2 — client et chantier (US-15)', () => {
  const pro = client({ id: 'c2', nom_ou_raison_sociale: 'Bâti-Rhône SARL', type_client: 'PRO' })
  const chantier = { id: 'ch1', client_id: 'c2', libelle: 'Bureaux', adresse_chantier: '3 quai Perrache, Lyon', notes_acces: null, actif: true, created_at: '2026-11-15T10:00:00Z' }

  it('rattache le client et le chantier choisis', async () => {
    simulerApi({ clients: [client({}), pro], ficheClient: fiche({ ...pro, chantiers: [chantier] }) })
    PATCH.mockResolvedValue(reponseApi(200, devisDe()) as never)
    const { routeur } = rendreApplication('/devis/d1/client', connecte)
    await userEvent.click(await screen.findByRole('radio', { name: /Bâti-Rhône SARL/ }))
    await userEvent.click(await screen.findByRole('radio', { name: /Bureaux/ }))
    await userEvent.click(screen.getByRole('button', { name: /Valider le client/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
    expect(PATCH).toHaveBeenCalledWith('/devis/{devis_id}', { ...chemin('d1'), body: { objet: 'Salle de bain', client_id: 'c2', chantier_id: 'ch1' } })
    // Devis manuel : ni élément cité, ni extrait audio de la dictée.
    expect(screen.queryByText('Cité dans la dictée')).not.toBeInTheDocument()
  })

  it('« Créer une fiche client » revient au devis avec le client créé', async () => {
    simulerApi({ clients: [client({}), pro], ficheClient: fiche({ ...pro, chantiers: [] }) })
    const { routeur } = rendreApplication('/devis/d1/client', connecte)
    const creer = await screen.findByRole('link', { name: /Créer une fiche client/ })
    expect(creer).toHaveAttribute('href', '/clients/nouveau')
    await userEvent.click(creer)
    expect(routeur.state.location.state).toEqual({ retour: '/devis/d1/client' })
    await routeur.navigate('/devis/d1/client', { state: { clientCree: 'c2' } })
    expect(await screen.findByRole('radio', { name: /Bâti-Rhône SARL/ })).toHaveAttribute('aria-checked', 'true')
  })
})

describe('E10 bis 1 et 2 — client et adresse cités dans la dictée (DEC-049)', () => {
  const dicte = devisDe({ mode_creation: 'VOCAL', demande_source_id: 'dem1', client_id: null, client_nom: null })

  it('client non reconnu : nom en titre, fiche préremplie, recherche amorcée sur le nom', async () => {
    simulerApi({ devis: dicte, clients: [client({ id: 'c3', nom_ou_raison_sociale: 'Jean Garnier' })] })
    const { routeur } = rendreApplication('/devis/d1/client', connecte)
    expect(await screen.findByText('M. Garnier')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Voir la transcription' })).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: /Rechercher un client/ })).toHaveValue('Garnier')
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/clients', expect.objectContaining({ params: { query: expect.objectContaining({ q: 'Garnier' }) } })))
    // Rien n'est rattaché ni créé tant que l'artisan n'a pas choisi (RG_01, US-15).
    expect(await screen.findByRole('radio', { name: /Jean Garnier/ })).toHaveAttribute('aria-checked', 'false')

    await userEvent.click(screen.getByRole('link', { name: /Créer la fiche « M. Garnier »/ }))
    expect(routeur.state.location.state).toEqual({
      retour: '/devis/d1/client',
      prerempli: { nom: 'M. Garnier', type_client: 'PARTICULIER', chantier_adresse: '12 rue des Lilas, Nantes', chantier_libelle: 'Salle de bain' },
    })
    expect(await screen.findByDisplayValue('M. Garnier')).toBeInTheDocument()
    expect(screen.getByDisplayValue('12 rue des Lilas, Nantes')).toBeInTheDocument()
    expect(screen.getByRole('checkbox', { name: /Le chantier est à cette adresse/ })).not.toBeChecked()
  })

  it('client reconnu par le serveur : déjà choisi ; l’adresse citée préremplit un nouveau chantier', async () => {
    simulerApi({ devis: { ...dicte, client_id: 'c1', client_nom: 'Jean Martin' }, clients: [client({})], demande: dictee({ client_cite: 'Jean Martin' }) })
    const { routeur } = rendreApplication('/devis/d1/client', connecte)
    expect(await screen.findByRole('radio', { name: /Jean Martin/ })).toHaveAttribute('aria-checked', 'true')
    expect(screen.queryByRole('link', { name: /Créer la fiche «/ })).not.toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Modifier/ })).not.toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: /Rechercher un client/ })).toHaveValue('')

    expect(await screen.findByText('12 rue des Lilas, Nantes')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: /Créer le chantier à cette adresse/ }))
    expect(routeur.state.location.pathname).toBe('/clients/c1/chantiers/nouveau')
    expect(await screen.findByDisplayValue('12 rue des Lilas, Nantes')).toBeInTheDocument()
    expect(screen.getByDisplayValue('Salle de bain')).toBeInTheDocument()
  })

  it('dictée sans client ni adresse cités : choix habituel et accès à la transcription', async () => {
    simulerApi({ devis: dicte, demande: dictee({ client_cite: null, type_client_cite: null, adresse_citee: null, texte: 'Pose de faïence murale' }) })
    rendreApplication('/devis/d1/client', connecte)
    expect(await screen.findByRole('link', { name: /Créer une fiche client/ })).toBeInTheDocument()
    expect(screen.queryByText('Cité dans la dictée')).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Voir la transcription' }))
    expect(screen.getByText(/Pose de faïence/)).toBeInTheDocument()
  })
})

describe('E10 bis — révision guidée d’un devis dicté, une carte par étape (DEC-051)', () => {
  const signalee = LIGNES.map((l) => (l.id === 'l2' ? { ...l, faible_confiance_ia: true } : l))
  const dicte = devisDe({ mode_creation: 'VOCAL', demande_source_id: 'dem1', client_id: null, client_nom: null, lignes: signalee })
  const chantierMartin = { id: 'ch1', client_id: 'c1', libelle: 'Salle de bain', adresse_chantier: '12 rue des Lilas, Nantes', notes_acces: null, actif: true, created_at: '2026-11-15T10:00:00Z' }
  const etape = () => screen.getByRole('progressbar', { name: 'Révision guidée' })

  it('client puis chantier : une carte à la fois, chaque choix enregistré avant la suivante', async () => {
    simulerApi({ devis: dicte, clients: [client({})], ficheClient: fiche({ chantiers: [chantierMartin] }) })
    PATCH.mockResolvedValue(reponseApi(200, { ...dicte, client_id: 'c1', client_nom: 'Jean Martin' }) as never)
    const { routeur } = rendreApplication('/devis/d1/revision/1', connecte)
    expect(await screen.findByText('Étape 1 sur 6')).toBeInTheDocument() // 3 lignes + client, chantier, oublis
    expect(etape()).toHaveAttribute('aria-valuenow', '1')
    expect(await screen.findByText('M. Garnier')).toBeInTheDocument()
    expect(screen.queryByText('Où a lieu le chantier ?')).not.toBeInTheDocument() // une seule carte

    // Rien n'est rattaché sans choix explicite (RG_01).
    await userEvent.click(screen.getByRole('button', { name: /Valider le client/ }))
    expect(await screen.findByText('Choisissez un client ou créez sa fiche.')).toBeInTheDocument()
    expect(PATCH).not.toHaveBeenCalled()

    await userEvent.click(await screen.findByRole('radio', { name: /Jean Martin/ }))
    await userEvent.click(screen.getByRole('button', { name: /Valider le client/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/revision/2'))
    expect(PATCH).toHaveBeenCalledWith('/devis/{devis_id}', { ...chemin('d1'), body: { client_id: 'c1', chantier_id: null } })

    expect(await screen.findByText('Où a lieu le chantier ?')).toBeInTheDocument()
    expect(etape()).toHaveAttribute('aria-valuenow', '2')
    await userEvent.click(await screen.findByRole('radio', { name: /Salle de bain/ }))
    await userEvent.click(screen.getByRole('button', { name: /Valider le chantier/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/revision/3'))
    expect(PATCH).toHaveBeenLastCalledWith('/devis/{devis_id}', { ...chemin('d1'), body: { chantier_id: 'ch1' } })
  })

  it('ligne signalée par l’IA : alerte, « Valider la ligne » la marque vérifiée et passe à la suivante', async () => {
    const avecClient = { ...dicte, client_id: 'c1', client_nom: 'Jean Martin' }
    simulerApi({ devis: avecClient })
    PATCH.mockResolvedValue(reponseApi(200, avecClient) as never)
    const { routeur } = rendreApplication('/devis/d1/revision/4', connecte)
    expect(await screen.findByText('Ligne 2 sur 3', { selector: 'p' })).toBeInTheDocument()
    expect(await screen.findByText(/L’IA n’est pas sûre de cette ligne/)).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Prix unitaire HT'), '80')
    await userEvent.click(screen.getByRole('button', { name: /Valider la ligne/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/revision/5'))
    expect(PATCH).toHaveBeenCalledWith('/devis/{devis_id}/lignes/{ligne_id}', {
      params: { path: { devis_id: 'd1', ligne_id: 'l2' } },
      body: { designation: 'Béton armé', type_ligne: 'FOURNITURE', unite: 'M3', quantite: '1', prix_unitaire_ht: '80', taux_tva: '20', remise: null, verifiee: true },
    })

    // Ligne sûre : enregistrée telle quelle, sans marque de vérification.
    expect(await screen.findByText('Ligne 3 sur 3', { selector: 'p' })).toBeInTheDocument()
    expect(screen.queryByText(/L’IA n’est pas sûre/)).not.toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: /Valider la ligne/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/revision/6'))
    expect(PATCH).toHaveBeenLastCalledWith('/devis/{devis_id}/lignes/{ligne_id}', expect.objectContaining({ body: expect.not.objectContaining({ verifiee: true }) }))
  })

  it('reprend à la première ligne non vérifiée', async () => {
    simulerApi({ devis: { ...dicte, client_id: 'c1', client_nom: 'Jean Martin' } })
    const { routeur } = rendreApplication('/devis/d1/revision', connecte)
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/revision/4'))
    expect(await screen.findByText(/L’IA n’est pas sûre de cette ligne/)).toBeInTheDocument()
  })

  it('tout vérifié : reprise à la dernière étape, suggestions d’oublis ajoutables/ignorables, puis E11', async () => {
    const oublis = [
      { id: 'ob1', designation: 'Ragréage', motif: 'Préparation du support', prestation_id: 'p1', type_ligne: 'MAIN_OEUVRE' as const, unite: 'M2' as const },
      { id: 'ob2', designation: 'Joints silicone', motif: 'Étanchéité douche', prestation_id: null, type_ligne: 'FORFAIT' as const, unite: 'ML' as const },
    ]
    simulerApi({ devis: { ...dicte, client_id: 'c1', client_nom: 'Jean Martin', lignes: LIGNES, oublis_possibles: oublis } })
    POST.mockResolvedValue(reponseApi(200, { ...dicte, client_id: 'c1', client_nom: 'Jean Martin', lignes: LIGNES, oublis_possibles: [oublis[1]] }) as never)
    DELETE.mockResolvedValue(reponseApi(200, { ...dicte, client_id: 'c1', client_nom: 'Jean Martin', lignes: LIGNES, oublis_possibles: [] }) as never)
    const { routeur } = rendreApplication('/devis/d1/revision/99', connecte) // étape hors du devis
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1/revision/6'))
    expect(await screen.findByRole('heading', { name: 'Oublis possibles' })).toBeInTheDocument()
    expect(screen.getByText('Dernière étape', { selector: 'p' })).toBeInTheDocument()
    const listeOublis = screen.getByRole('list', { name: 'Suggestions d’oublis possibles' })
    const itemRag = within(listeOublis).getByText('Ragréage').closest('li')!
    await userEvent.click(within(itemRag).getByRole('button', { name: 'Ajouter' }))
    await waitFor(() =>
      expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/oublis/{oubli_id}/ajouter', {
        params: { path: { devis_id: 'd1', oubli_id: 'ob1' } },
      }),
    )
    const itemJoints = within(screen.getByRole('list', { name: 'Suggestions d’oublis possibles' })).getByText('Joints silicone').closest('li')!
    await userEvent.click(within(itemJoints).getByRole('button', { name: 'Ignorer' }))
    await waitFor(() =>
      expect(DELETE).toHaveBeenCalledWith('/devis/{devis_id}/oublis/{oubli_id}', {
        params: { path: { devis_id: 'd1', oubli_id: 'ob2' } },
      }),
    )
    expect(screen.getByRole('link', { name: /Ajouter une ligne à la main/ })).toHaveAttribute('href', '/devis/d1/lignes/nouvelle')
    await userEvent.click(screen.getByRole('button', { name: /^Récapitulatif/ }))
    expect(routeur.state.location.pathname).toBe('/devis/d1/recapitulatif')
  })

  it('E10 propose de reprendre la révision d’un devis dicté inachevé, jamais d’un devis manuel ou validé', async () => {
    simulerApi({ devis: { ...dicte, client_id: 'c1', client_nom: 'Jean Martin' } })
    rendreApplication('/devis/d1', connecte)
    expect(await screen.findByRole('link', { name: /Reprendre la révision guidée/ })).toHaveAttribute('href', '/devis/d1/revision')
  })

  it('devis manuel : pas de bandeau ; devis validé : révision inaccessible (RG_05)', async () => {
    simulerApi({ devis: devisDe({ lignes: signalee }) })
    const { routeur } = rendreApplication('/devis/d1', connecte)
    expect(await screen.findByText('Béton armé')).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Reprendre la révision guidée/ })).not.toBeInTheDocument()

    simulerApi({ devis: { ...valide, demande_source_id: 'dem1' } })
    await routeur.navigate('/devis/d9/revision/1')
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1')) // retour au devis, lecture seule
  })
})

describe('liste des devis (D06, US-33)', () => {
  it('filtre par statut et par archives', async () => {
    simulerApi()
    rendreApplication('/devis', connecte)
    const lien = await screen.findByRole('link', { name: /Salle de bain/ })
    expect(lien).toHaveAttribute('href', '/devis/d1')
    expect(within(lien).getByText('Brouillon · Jean Martin')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Validés' }))
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/devis', { params: { query: { q: undefined, statut: 'VALIDE', archives: false, decalage: 0 } } }))
    await userEvent.click(screen.getByRole('button', { name: 'Archivés' }))
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/devis', { params: { query: { q: undefined, statut: undefined, archives: true, decalage: 0 } } }))
    expect(screen.getByRole('group', { name: 'Devis en cours et taux d’acceptation : Bientôt disponible' })).toBeInTheDocument()
  })
})

describe('E15 et E15 bis — retour du client (US-18)', () => {
  const envoye = { ...valide, envoye_le: '2026-11-22T10:00:00Z', reponse_client_le: '2026-11-26T13:32:00Z' }

  it('accepté : suivi, prochaines étapes en « Bientôt », jamais « signé »', async () => {
    simulerApi({ devis: devisDe({ ...envoye, statut: 'ACCEPTE' }) })
    rendreApplication('/devis/d1/retour', connecte)
    expect(await screen.findByRole('heading', { name: 'Devis accepté' })).toBeInTheDocument()
    for (const nom of ['Planifier le chantier', 'Envoyer la copie signée', 'Acompte exigible']) {
      expect(screen.getByRole('group', { name: `${nom} : Bientôt disponible` })).toHaveAttribute('aria-disabled', 'true')
    }
    expect(screen.queryByText(/a signé/)).not.toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Étapes du devis' })).getAllByRole('listitem')).toHaveLength(4)
  })

  it('refusé : motif du client éditable, rectifier crée la version suivante, clore archive après confirmation', async () => {
    simulerApi({ devis: devisDe({ ...envoye, statut: 'REFUSE' }) })
    PATCH.mockResolvedValue(reponseApi(200, devisDe({ ...envoye, statut: 'REFUSE', motif_refus: 'Trop cher' })) as never)
    POST.mockResolvedValue(reponseApi(201, devisDe({ id: 'd2', numero_version: 2 })) as never)
    const { routeur } = rendreApplication('/devis/d1/retour', connecte)
    expect(await screen.findByRole('heading', { name: 'Devis non accepté' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Noter un motif' }))
    await userEvent.type(screen.getByLabelText('Motif indiqué par le client'), 'Trop cher')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le motif' }))
    await waitFor(() =>
      expect(PATCH).toHaveBeenCalledWith('/devis/{devis_id}/motif-refus', {
        params: { path: { devis_id: 'd1' } },
        body: { motif_refus: 'Trop cher' },
      }),
    )
    await userEvent.click(screen.getByRole('button', { name: /Clore le dossier/ }))
    expect(POST).not.toHaveBeenCalled()
    await userEvent.click(within(screen.getByRole('alertdialog')).getByRole('button', { name: 'Clore le dossier' }))
    await waitFor(() => expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/archiver', chemin('d1')))
    POST.mockClear()
    await userEvent.click(screen.getByRole('button', { name: /Rectifier le devis/ }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d2'))
    expect(POST).toHaveBeenCalledWith('/devis/{devis_id}/nouvelle-version', chemin('d1'))
  })

  it('un devis sans réponse du client renvoie vers le devis', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/devis/d1/retour', connecte)
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/devis/d1'))
  })
})

describe('accès à la création manuelle', () => {
  it('E19 : « Nouveau devis » ouvre E30 pour ce client', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/clients/c1', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Nouveau devis' }))
    expect(routeur.state.location.pathname).toBe('/devis/catalogue')
    expect(routeur.state.location.search).toBe('?client=c1')
  })

  it('l’accueil mène à la liste des devis', async () => {
    simulerApi()
    rendreApplication('/accueil', connecte)
    expect(await screen.findByRole('link', { name: /Devis/ })).toHaveAttribute('href', '/devis')
  })
})
