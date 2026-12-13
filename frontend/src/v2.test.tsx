import { fireEvent, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from './api/client'
import {
  lireClientsCache,
  lireDevisCache,
  lirePrestationsCache,
  sauvegarderClientsCache,
  sauvegarderDevisCache,
  sauvegarderPrestationsCache,
  viderCacheHorsLigne,
} from './horsLigne/cacheLocal'
import { conditionsSignees, getParChemin, rendreApplication, reponseApi } from './test/rendu'

vi.mock('./api/client', () => ({
  api: {
    GET: vi.fn(),
    POST: vi.fn(),
    PATCH: vi.fn(),
    PUT: vi.fn(),
    DELETE: vi.fn(),
  },
}))

const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const PATCH = vi.mocked(api.PATCH)
const DELETE = vi.mocked(api.DELETE)
const connecte = { statut: 'connecte' as const }

const ME_PROPRIO = {
  utilisateur: {
    id: 'u1',
    email: 'camille@lemoine.fr',
    prenom: 'Camille',
    nom: 'Lemoine',
    role: 'PROPRIETAIRE',
    email_verifie: true,
    created_at: '2026-11-01T00:00:00Z',
  },
  entreprise: {
    id: 'e1',
    nom_commercial: 'Studio Lemoine',
    forme_juridique: 'SARL',
    capital_social: null,
    siret: '73282932000074',
    immatriculation_registre: 'RCS Lyon',
    numero_tva_intracom: 'FR12345678901',
    adresse_siege: '1 rue A, Lyon',
    email_contact: 'a@b.fr',
    telephone_contact: '0600000000',
    iban_rib: 'FR76',
    logo_url: null,
    soumis_decennale: true,
    decennale_assureur: 'X',
    decennale_assureur_adresse: 'Y',
    decennale_numero: 'Z',
    decennale_zone: 'France',
    decennale_date_validite: '2030-01-01',
    decennale_expiree: false,
    autres_assurances: [],
    code_ape: null,
    regime_tva: 'ASSUJETTI',
    taux_tva_defaut: '20.00',
    conditions_paiement_defaut: 'À réception',
    penalites_retard_defaut: null,
    mention_dechets_defaut: null,
    mediateur_consommation: null,
    profil_complet: true,
    statut_abonnement: 'ESSAI',
    pdp_active: false,
    pdp_identifiant_tiers: null,
    relances_auto_actives: false,
    relances_delais_jours: [3, 7, 14],
    relances_max: 2,
    relances_message_defaut: null,
    created_at: '2026-11-01T00:00:00Z',
  },
}

beforeEach(async () => {
  GET.mockReset()
  POST.mockReset()
  PATCH.mockReset()
  DELETE.mockReset()
  await viderCacheHorsLigne()
})

describe('V1.5 & V2 — Paramètres, Équipe, SES eIDAS, Factures, Stripe et Hors ligne', () => {
  it('Paramètres E20 : enregistre relances automatiques et configuration PDP', async () => {
    GET.mockImplementation(
      getParChemin({
        '/me': ME_PROPRIO,
        '/consentements': conditionsSignees,
        '/entreprise/relances': {
          relances_auto_actives: false,
          relances_delais_jours: [3, 7, 14],
          relances_max: 2,
          relances_message_defaut: '',
        },
      }) as never,
    )
    PATCH.mockImplementation(((chemin: string, opts: { body: Record<string, unknown> }) => {
      if (chemin === '/entreprise/relances') {
        return Promise.resolve(reponseApi(200, opts.body))
      }
      return Promise.resolve(reponseApi(200, { ...ME_PROPRIO.entreprise, ...opts.body }))
    }) as never)

    rendreApplication('/parametres', connecte)
    expect(await screen.findByRole('heading', { name: 'Paramètres' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('switch', { name: 'Activer les relances automatiques' }))
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer les relances' }))
    await waitFor(() =>
      expect(PATCH).toHaveBeenCalledWith('/entreprise/relances', {
        body: expect.objectContaining({ relances_auto_actives: true }),
      }),
    )

    await userEvent.click(screen.getByRole('switch', { name: 'Activer le dépôt automatique / manuel vers la PDP' }))
    await userEvent.type(screen.getByLabelText('Identifiant tiers PDP (optionnel)'), 'PDP-123')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer les réglages PDP' }))
    await waitFor(() =>
      expect(PATCH).toHaveBeenCalledWith('/entreprise', {
        body: { pdp_active: true, pdp_identifiant_tiers: 'PDP-123' },
      }),
    )
  })

  it('Équipe E06 & acceptation invitation collaborateur (US-03)', async () => {
    const membres = [
      {
        id: 'u1',
        email: 'camille@lemoine.fr',
        prenom: 'Camille',
        nom: 'Lemoine',
        role: 'PROPRIETAIRE',
        email_verifie: true,
        created_at: '2026-11-01T00:00:00Z',
      },
    ]
    GET.mockImplementation(
      getParChemin({
        '/me': ME_PROPRIO,
        '/consentements': conditionsSignees,
        '/equipe': membres,
      }) as never,
    )
    POST.mockResolvedValue(
      reponseApi(201, {
        id: 'u2',
        email: 'luc@lemoine.fr',
        prenom: 'Luc',
        nom: 'Durand',
        role: 'COLLABORATEUR',
        email_verifie: false,
        created_at: '2026-12-01T00:00:00Z',
      }) as never,
    )

    rendreApplication('/parametres/equipe', connecte)
    expect(await screen.findByText('Camille Lemoine')).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText('Adresse e-mail'), 'luc@lemoine.fr')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer l’invitation' }))
    await waitFor(() => expect(POST).toHaveBeenCalledWith('/equipe/inviter', expect.anything()))
    expect(await screen.findByText(/Invitation envoyée à luc@lemoine\.fr/)).toBeInTheDocument()

    // Page publique d'acceptation
    POST.mockResolvedValue(reponseApi(200, { message: 'Compte activé !' }) as never)
    rendreApplication('/invitation-collaborateur?token=jeton-invite-test')
    await userEvent.type(screen.getByLabelText(/Nouveau mot de passe/), 'MotDePasseSolide2026!')
    await userEvent.type(screen.getByLabelText(/Confirmer le mot de passe/), 'MotDePasseSolide2026!')
    await userEvent.click(screen.getByRole('checkbox', { name: /Conditions Générales/ }))
    await userEvent.click(screen.getByRole('checkbox', { name: /Politique de confidentialité/ }))
    await userEvent.click(screen.getByRole('button', { name: 'Activer mon accès' }))
    await waitFor(() => expect(POST).toHaveBeenCalledWith('/auth/accepter-invitation', expect.anything()))
    expect(await screen.findByText('Compte activé !')).toBeInTheDocument()
  })

  it('Signature SES eIDAS sur /public/devis/:jeton (US-38)', async () => {
    GET.mockImplementation(
      getParChemin({
        '/public/devis/{jeton}/info': {
          numero_devis: 'D-2026-042',
          type_devis: 'STANDARD',
          numero_devis_principal: null,
          entreprise_nom: 'Studio Lemoine',
          client_nom: 'Jean Martin',
          client_email_masque: 'j***@exemple.fr',
          client_telephone_masque: '+33***44',
          objet: 'Salle de bain',
          total_ttc: '2047.00',
          acompte_pourcentage: '30',
          montant_acompte_ttc: '614.10',
          date_emission: '2026-12-01',
          date_validite: '2026-12-31',
          statut: 'ENVOYE',
          reponse_client_le: null,
          motif_refus: null,
          expire_le: '2027-01-01T00:00:00Z',
          signataire_nom: null,
          signe_le: null,
          pdf_signe_disponible: false,
        },
      }) as never,
    )
    POST.mockImplementation(((chemin: string) => {
      if (chemin === '/public/devis/{jeton}/signature/otp') {
        return Promise.resolve(
          reponseApi(200, {
            canal: 'SMS',
            destinataire_masque: '+33***44',
            expire_le: '2026-12-01T12:10:00Z',
            code_dev: '654321',
          }),
        )
      }
      return Promise.resolve(
        reponseApi(200, {
          id: 'sig-1',
          devis_id: 'd1',
          signataire_nom: 'Jean Martin',
          canal_otp: 'SMS',
          mention_accord: 'Bon pour accord',
          hash_pdf_original: 'a'.repeat(64),
          hash_pdf_signe: 'b'.repeat(64),
          otp_verifie_le: '2026-12-01T12:02:00Z',
          signe_le: '2026-12-01T12:02:00Z',
          pdf_signe_disponible: true,
        }),
      )
    }) as never)

    // Stub toDataURL + 2d context minimal pour jsdom
    vi.spyOn(HTMLCanvasElement.prototype, 'getContext').mockReturnValue({
      scale: vi.fn(),
      beginPath: vi.fn(),
      moveTo: vi.fn(),
      lineTo: vi.fn(),
      stroke: vi.fn(),
      clearRect: vi.fn(),
    } as never)
    vi.spyOn(HTMLCanvasElement.prototype, 'toDataURL').mockReturnValue('data:image/png;base64,iVBORw0KGgo=')

    rendreApplication('/public/devis/jeton-public-test')
    await userEvent.click(await screen.findByRole('button', { name: /Accepter et signer électroniquement/ }))

    const canvas = screen.getByLabelText('Zone de signature')
    fireEvent.pointerDown(canvas, { pointerId: 1, clientX: 20, clientY: 20 })
    fireEvent.pointerMove(canvas, { pointerId: 1, clientX: 90, clientY: 45 })
    fireEvent.pointerUp(canvas, { pointerId: 1, clientX: 90, clientY: 45 })

    await userEvent.click(screen.getByRole('checkbox', { name: /Bon pour accord/ }))
    await userEvent.click(screen.getByRole('button', { name: /Recevoir par SMS/ }))
    expect(await screen.findByText(/Code simulateur : 654321/)).toBeInTheDocument()

    await userEvent.type(screen.getByLabelText(/Code de confirmation/), '654321')
    await userEvent.click(screen.getByRole('button', { name: 'Signer et accepter' }))
    expect(await screen.findByText('Devis accepté et signé')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Télécharger le devis signé/ })).toBeInTheDocument()
  })

  it('Facturation Factur-X & PDP (US-39, US-41)', async () => {
    const brouillon = {
      id: 'f1',
      numero: null,
      type_facture: 'FINALE',
      statut: 'BROUILLON',
      pdp_statut: 'NON_TRANSMISE',
      pdp_reference: null,
      pdp_erreur: null,
      client_id: 'c1',
      client_nom: 'Jean Martin',
      devis_id: null,
      objet: 'Rénovation',
      total_ht: '100.00',
      total_tva: '20.00',
      total_ttc: '120.00',
      montant_regle_ttc: '0.00',
      montant_avoirs_ttc: '0.00',
      remise_globale: null,
      remise_globale_ht: '0.00',
      reste_a_payer_ttc: '120.00',
      blocages_emission: [],
      lignes: [
        {
          id: 'lf1',
          ordre: 1,
          designation: 'Prestation',
          type_ligne: 'FORFAIT',
          unite: 'FORFAIT',
          quantite: '1.00',
          prix_unitaire_ht: '100.00',
          taux_tva: '20.00',
          total_ligne_ht: '100.00',
          remise: null,
        },
      ],
      totaux_tva: [{ taux_tva: '20.00', base_ht: '100.00', montant_tva: '20.00' }],
      reglements: [],
      created_at: '2026-12-01T10:00:00Z',
    }
    const emise = { ...brouillon, numero: 'F-2026-001', statut: 'EMISE', pdp_statut: 'NON_TRANSMISE' }
    const deposee = { ...emise, pdp_statut: 'DEPOSEE', pdp_reference: 'PDP-REF-1' }

    GET.mockImplementation(
      getParChemin({
        '/me': ME_PROPRIO,
        '/consentements': conditionsSignees,
        '/factures': [brouillon],
        '/factures/compteurs': {
          nb_emises: 1,
          nb_en_retard: 0,
          ca_facture_ttc: '120.00',
          ca_encaisse_ttc: '0.00',
          reste_a_encaisser_ttc: '120.00',
        },
        '/factures/{facture_id}': brouillon,
      }) as never,
    )
    POST.mockImplementation(((chemin: string) => {
      if (chemin === '/factures/{facture_id}/emettre') return Promise.resolve(reponseApi(200, emise))
      if (chemin === '/factures/{facture_id}/transmettre-pdp') return Promise.resolve(reponseApi(200, deposee))
      return Promise.resolve(reponseApi(200, emise))
    }) as never)

    rendreApplication('/factures', connecte)
    expect(await screen.findByText(/Brouillon · Rénovation/)).toBeInTheDocument()

    rendreApplication('/factures/f1', connecte)
    // Émettre et supprimer sont définitifs : rien ne part sans confirmation.
    await userEvent.click(await screen.findByRole('button', { name: 'Supprimer ce brouillon' }))
    await userEvent.click(screen.getByRole('button', { name: 'Annuler' }))
    expect(DELETE).not.toHaveBeenCalled()
    await userEvent.click(screen.getByRole('button', { name: 'Émettre la facture' }))
    expect(POST).not.toHaveBeenCalled()
    expect(screen.getByRole('alertdialog')).toHaveTextContent(/120,00.*numéro définitif/)
    await userEvent.click(screen.getByRole('button', { name: 'Oui, émettre' }))
    expect(await screen.findByText('F-2026-001')).toBeInTheDocument()
    expect(screen.queryByText('EMISE')).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Transmettre à la PDP' }))
    expect(await screen.findByText('PDP déposée')).toBeInTheDocument()
  })

  it('Nouvelle facture : aucun prix ni désignation supposés (RG_02)', async () => {
    GET.mockImplementation(
      getParChemin({
        '/me': ME_PROPRIO,
        '/consentements': conditionsSignees,
        '/clients': [{ id: 'c1', nom_ou_raison_sociale: 'Jean Martin' }],
      }) as never,
    )
    rendreApplication('/factures/nouvelle?client_id=c1', connecte)

    const prix = await screen.findByLabelText('PU HT (€)')
    expect(prix).toHaveValue('')
    expect(screen.getByLabelText('Désignation')).toHaveValue('')
    await screen.findByRole('option', { name: 'Jean Martin' })

    await userEvent.type(screen.getByLabelText('Désignation'), 'Pose de carrelage')
    await userEvent.click(screen.getByRole('button', { name: /Créer le brouillon/ }))
    expect(await screen.findByText(/indiquez la désignation et le prix/)).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('Facture de solde : la déduction d’un acompte ne se retire pas', async () => {
    const ligne = {
      ordre: 1,
      type_ligne: 'FORFAIT',
      unite: 'FORFAIT',
      prix_unitaire_ht: '100.00',
      taux_tva: '20.00',
      remise: null,
    }
    GET.mockImplementation(
      getParChemin({
        '/me': ME_PROPRIO,
        '/consentements': conditionsSignees,
        '/factures/{facture_id}': {
          id: 'f2',
          numero: null,
          type_facture: 'SOLDE',
          statut: 'BROUILLON',
          pdp_statut: 'NON_TRANSMISE',
          client_nom: 'Jean Martin',
          total_ht: '70.00',
          total_tva: '14.00',
          total_ttc: '84.00',
          montant_regle_ttc: '0.00',
          montant_avoirs_ttc: '0.00',
          remise_globale: null,
          remise_globale_ht: '0.00',
          reste_a_payer_ttc: '84.00',
          blocages_emission: [],
          lignes: [
            { ...ligne, id: 'l1', designation: 'Travaux', quantite: '1.00', total_ligne_ht: '100.00', facture_deduite_id: null },
            { ...ligne, id: 'l2', designation: 'Acompte F-2026-001 déduit', quantite: '-1.00', total_ligne_ht: '-30.00', facture_deduite_id: 'f1' },
          ],
          totaux_tva: [],
          reglements: [],
        },
      }) as never,
    )
    rendreApplication('/factures/f2', connecte)
    expect(await screen.findByText('Acompte F-2026-001 déduit')).toBeInTheDocument()
    expect(screen.getAllByRole('button', { name: 'Retirer' })).toHaveLength(1)
  })

  it('MonCompte Stripe Billing 19,99 HT / 23,99 TTC & essai 14 j (US-49 V2)', async () => {
    GET.mockImplementation(
      getParChemin({
        '/me': ME_PROPRIO,
        '/consentements': conditionsSignees,
        '/abonnement': {
          statut: 'ESSAI',
          mode: 'simulateur',
          plan_code: 'PRO_MENSUEL',
          prix_ht_mensuel: '19.99',
          prix_ttc_mensuel: '23.99',
          moyen_paiement: null,
          essai_fin_le: '2026-12-20T00:00:00Z',
          jours_essai_restants: 11,
          periode_courante_fin_le: null,
          annulation_fin_periode: false,
          stripe_configure: false,
          factures: [],
        },
        '/devis/compteurs': {
          a_valider: 0,
          prix_a_renseigner: 0,
          devis_prix_a_renseigner: 0,
          dernier_sans_prix: null,
          chiffre_du_mois_ttc: '0.00',
          devis_du_mois: 0,
          dossiers_en_cours: 0,
          devis_acceptes: 0,
          devis_refuses: 0,
          taux_acceptation: null,
        },
        '/clients/compteur': { clients: 0 },
        '/prestations': [],
      }) as never,
    )
    POST.mockResolvedValue(reponseApi(200, { url: 'http://localhost:5173/mon-compte?stripe=sim-checkout', session_id: 'cs_1', mode: 'simulateur' }) as never)

    rendreApplication('/mon-compte', connecte)
    expect(await screen.findByText(/19,99 € HT\/mois \(23,99 € TTC\)/)).toBeInTheDocument()
    expect(await screen.findByText(/il reste 11 jours/)).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Souscrire (CB / SEPA)' }))
    expect(await screen.findByText(/Session Stripe Checkout prête/)).toBeInTheDocument()
  })

  it('Cache Dexie hors ligne & sidebar desktop D00 (V1.5)', async () => {
    await sauvegarderDevisCache([
      {
        id: 'd-off',
        dossier_id: 'dos1',
        numero: 'D-2026-099',
        numero_dossier: 'D-2026-099',
        numero_version: 1,
        type_devis: 'STANDARD',
        statut: 'VALIDE',
        mode_creation: 'MANUEL',
        objet: 'Devis hors ligne',
        client_id: 'c1',
        client_nom: 'Client Local',
        total_ht: '100.00',
        total_ttc: '120.00',
        created_at: '2026-12-01T10:00:00Z',
        valide_le: '2026-12-01T10:05:00Z',
        envoye_le: null,
        reponse_client_le: null,
        archive_le: null,
      },
    ])
    await sauvegarderClientsCache([
      {
        id: 'c-off',
        nom_ou_raison_sociale: 'Client Cache',
        type_client: 'PARTICULIER',
        siret: null,
        email: null,
        telephone: null,
        adresse_facturation: 'Lyon',
        actif: true,
        nb_devis_en_cours: 0,
        created_at: '2026-12-01T10:00:00Z',
      },
    ])
    await sauvegarderPrestationsCache([
      {
        id: 'p-off',
        designation: 'Pose parquet',
        type_ligne: 'MAIN_OEUVRE',
        unite: 'M2',
        prix_unitaire_ht: '45.00',
        actif: true,
        prix_a_confirmer: false,
        metier: null,
        alias: [],
        created_at: '2026-12-01T10:00:00Z',
      },
    ])

    expect(await lireDevisCache()).toHaveLength(1)
    expect(await lireClientsCache()).toHaveLength(1)
    expect(await lirePrestationsCache()).toHaveLength(1)

    await viderCacheHorsLigne()
    expect(await lireDevisCache()).toHaveLength(0)

    // Sidebar desktop D00 active quand matchMedia(min-width: 1024px) correspond
    const origMatchMedia = window.matchMedia
    window.matchMedia = vi.fn().mockImplementation((q: string) => ({
      matches: q.includes('1024px'),
      media: q,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
    }))
    try {
      GET.mockImplementation(
        getParChemin({
          '/me': ME_PROPRIO,
          '/consentements': conditionsSignees,
          '/entreprise/relances': {
            relances_auto_actives: false,
            relances_delais_jours: [3, 7],
            relances_max: 2,
            relances_message_defaut: null,
          },
        }) as never,
      )
      rendreApplication('/parametres', connecte)
      expect(await screen.findByRole('navigation', { name: 'Menu ordinateur' })).toBeInTheDocument()
      expect(screen.getByRole('link', { name: 'Factures' })).toBeInTheDocument()
    } finally {
      window.matchMedia = origMatchMedia
    }
  })
})
