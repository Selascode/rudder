import { describe, expect, it } from 'vitest'
import {
  cibleBlocage,
  corpsConditions,
  corpsLigne,
  type Devis,
  estModifiable,
  estNul,
  libelleRemise,
  libelleStatut,
  libelleTaux,
  type Ligne,
  pasQuantite,
  pourcentageValide,
  quantiteAffichee,
  quantiteTexte,
  resumeConditions,
  sansZerosInutiles,
  schemaConditions,
  schemaLigne,
  titreDevis,
  type ValeursLigne,
  valeursConditions,
} from './devis'

const ligne = (surcharges: Partial<Ligne> = {}): Ligne => ({
  id: 'l1', ordre: 1, prestation_catalogue_id: null, designation: 'Béton armé', type_ligne: 'FOURNITURE', unite: 'M3',
  quantite: '1.00', prix_unitaire_ht: null, prix_a_renseigner: true, taux_tva: '20.00', remise: null,
  faible_confiance_ia: false, total_ligne_ht: '0.00', ...surcharges,
})

describe('mise en forme en texte (RG_03 : aucune conversion en flottant)', () => {
  it('retire les zéros inutiles sans passer par un nombre', () => {
    expect(sansZerosInutiles('20.00')).toBe('20')
    expect(sansZerosInutiles('5.50')).toBe('5.5')
    expect(sansZerosInutiles('2.75')).toBe('2.75')
    expect(sansZerosInutiles('100')).toBe('100')
    expect(sansZerosInutiles('12345678.10')).toBe('12345678.1')
  })

  it('affiche taux, quantités et remises à la française', () => {
    expect(libelleTaux('5.50')).toBe('5,5 %')
    expect(libelleTaux('20.00')).toBe('20 %')
    expect(quantiteAffichee('1.50')).toBe('1,5')
    expect(libelleRemise(null)).toBe('0 %')
    expect(libelleRemise({ type: 'POURCENTAGE', valeur: '12.50' })).toBe('12,5 %')
    expect(libelleRemise({ type: 'MONTANT', valeur: '1500.00' })).toBe('1 500,00 €')
  })

  it('reconnaît un montant nul', () => {
    expect(estNul('0.00')).toBe(true)
    expect(estNul('0')).toBe(true)
    expect(estNul('0.01')).toBe(false)
    expect(estNul('10.00')).toBe(false)
  })
})

describe('quantité', () => {
  it('accepte une quantité positive à 2 décimales au plus', () => {
    expect(quantiteTexte('2,75')).toBe('2.75')
    expect(quantiteTexte('1 000')).toBe('1000')
    expect(quantiteTexte('0')).toBeNull()
    expect(quantiteTexte('0,00')).toBeNull()
    expect(quantiteTexte('-1')).toBeNull()
    expect(quantiteTexte('1,234')).toBeNull()
    expect(quantiteTexte('123456789')).toBeNull() // numeric(10,2)
  })

  it('− / + changent la partie entière et gardent les décimales', () => {
    expect(pasQuantite('2,5', 1)).toBe('3,5')
    expect(pasQuantite('1', 1)).toBe('2')
    expect(pasQuantite('2', -1)).toBe('1')
    expect(pasQuantite('1,5', -1)).toBe('0,5')
    expect(pasQuantite('1', -1)).toBeNull() // jamais 0
    expect(pasQuantite('0,5', -1)).toBeNull()
    expect(pasQuantite('99999999', 1)).toBeNull()
    expect(pasQuantite('', 1)).toBe('1')
  })
})

describe('remise', () => {
  it('borne un pourcentage à 100', () => {
    expect(pourcentageValide('100')).toBe(true)
    expect(pourcentageValide('100.00')).toBe(true)
    expect(pourcentageValide('99.99')).toBe(true)
    expect(pourcentageValide('050')).toBe(true)
    expect(pourcentageValide('100.01')).toBe(false)
    expect(pourcentageValide('101')).toBe(false)
  })

  it('refuse une remise invalide dans le formulaire de ligne', () => {
    const base: ValeursLigne = {
      designation: 'Pose', type_ligne: 'MAIN_OEUVRE', unite: 'M2', quantite: '1', prix: '45', taux: '20',
      remise: 'POURCENTAGE', remiseValeur: '120', enregistrerAuCatalogue: false,
    }
    expect(schemaLigne.safeParse(base).success).toBe(false)
    expect(schemaLigne.safeParse({ ...base, remiseValeur: '12,5' }).success).toBe(true)
    expect(schemaLigne.safeParse({ ...base, remise: 'MONTANT', remiseValeur: '120' }).success).toBe(true)
    expect(schemaLigne.safeParse({ ...base, remise: 'AUCUNE', remiseValeur: 'n’importe quoi' }).success).toBe(true)
  })
})

describe('corps envoyé à l’API', () => {
  it('envoie montants, quantités et taux en texte ; prix vide = « À renseigner » (RG_02)', () => {
    const corps = corpsLigne({
      designation: ' Béton armé ', type_ligne: 'FOURNITURE', unite: 'M3', quantite: '2,75', prix: '', taux: '5.5',
      remise: 'AUCUNE', remiseValeur: '', enregistrerAuCatalogue: false,
    })
    expect(corps).toEqual({ designation: 'Béton armé', type_ligne: 'FOURNITURE', unite: 'M3', quantite: '2.75', prix_unitaire_ht: null, taux_tva: '5.5', remise: null })
  })

  it('normalise prix et remise saisis à la française', () => {
    const corps = corpsLigne({
      designation: 'Pose', type_ligne: 'MAIN_OEUVRE', unite: 'M2', quantite: '1', prix: '1 900,5', taux: '20',
      remise: 'MONTANT', remiseValeur: '50,00', enregistrerAuCatalogue: true,
    })
    expect(corps.prix_unitaire_ht).toBe('1900.5')
    expect(corps.remise).toEqual({ type: 'MONTANT', valeur: '50.00' })
  })
})

describe('statut et titre', () => {
  it('« Archivé » prime sur le dernier statut ; seuls brouillons et « À valider » se modifient', () => {
    expect(libelleStatut({ statut: 'REFUSE', archive_le: '2026-12-01T10:00:00Z' })).toBe('Archivé')
    expect(libelleStatut({ statut: 'A_VALIDER', archive_le: null })).toBe('À valider')
    expect(estModifiable({ statut: 'BROUILLON', archive_le: null })).toBe(true)
    expect(estModifiable({ statut: 'A_VALIDER', archive_le: null })).toBe(true)
    expect(estModifiable({ statut: 'VALIDE', archive_le: null })).toBe(false)
    expect(estModifiable({ statut: 'BROUILLON', archive_le: '2026-12-01T10:00:00Z' })).toBe(false)
  })

  it('compose le titre avec l’objet et le client', () => {
    expect(titreDevis({ objet: 'Salle de bain', client_nom: 'Martin' })).toBe('Salle de bain — Martin')
    expect(titreDevis({ objet: null, client_nom: 'Martin' })).toBe('Martin')
    expect(titreDevis({ objet: null, client_nom: null })).toBe('Devis sans titre')
  })
})

describe('« Avant de valider » : chaque blocage de l’API mène à sa correction', () => {
  const devis = { id: 'd1', client_id: 'c1', lignes: [ligne({ id: 'ok', prix_a_renseigner: false, prix_unitaire_ht: '10.00' }), ligne({ id: 'vide' })] }
  const recap = { retour: '/devis/d1/recapitulatif' }

  // Messages exacts du service m5 (`_blocages`) : un changement côté API doit casser ce test.
  it.each([
    ['Complétez le profil de l\'entreprise (mentions légales obligatoires).', '/onboarding/entreprise', undefined],
    ['Client particulier : ajoutez le médiateur de la consommation au profil de l\'entreprise.', '/onboarding/paiement', recap],
    ['Client professionnel : indiquez les pénalités de retard et l\'indemnité de 40 €.', '/onboarding/paiement', recap],
    ['Choisissez un client.', '/devis/d1/client', undefined],
    ['Le client de ce devis est désactivé : choisissez-en un autre.', '/devis/d1/client', undefined],
    ['Ajoutez l\'adresse de facturation du client.', '/clients/c1/modifier', recap],
    ['Ajoutez au moins une ligne.', '/devis/d1/catalogue', undefined],
    ['1 prix « À renseigner » à compléter (RG_02).', '/devis/d1/lignes/vide', undefined],
  ])('%s', (message, vers, etat) => {
    const cible = cibleBlocage(message, devis)
    expect(cible?.vers).toBe(vers)
    expect(cible?.etat).toEqual(etat) // retour au récapitulatif quand l'écran le permet
  })

  it('franchise : mène à la première ligne dont la TVA n’est pas à 0', () => {
    const lignes = [ligne({ id: 'zero', taux_tva: '0.00' }), ligne({ id: 'vingt', taux_tva: '20.00' })]
    expect(cibleBlocage('TVA non applicable en franchise en base (art. 293 B du CGI) : taux à 0.', { ...devis, lignes })?.vers).toBe('/devis/d1/lignes/vingt')
  })

  it('sans correction possible dans l’application : pas de lien', () => {
    expect(cibleBlocage('Abonnement suspendu : contactez Rudder pour le réactiver.', devis)).toBeNull()
    expect(cibleBlocage('Message inconnu', devis)).toBeNull()
  })
})

describe('conditions propres au devis (DEC-045)', () => {
  const conditions = (surcharges: Partial<Devis> = {}): Devis => ({
    statut: 'BROUILLON', archive_le: null, duree_validite_jours: 30, date_validite: null, delai_intervention: null,
    conditions_paiement: null, penalites_retard: null, mention_dechets: null, ...surcharges,
  }) as never // seuls les champs lus par les conditions comptent ici
  const profil = { conditions_paiement_defaut: 'À réception', penalites_retard_defaut: null, mention_dechets_defaut: 'Déchetterie' }

  it('prérempli avec le texte du devis, sinon celui du profil ; null au corps quand le profil est choisi', () => {
    const v = valeursConditions(conditions({ penalites_retard: 'BCE + 10' }), profil)
    expect(v).toEqual({
      duree: '30',
      delai: '',
      conditions_paiement: { propre: false, texte: 'À réception' },
      penalites_retard: { propre: true, texte: 'BCE + 10' },
      mention_dechets: { propre: false, texte: 'Déchetterie' },
    })
    expect(corpsConditions({ ...v, duree: ' 45 ', delai: '  ' })).toEqual({
      duree_validite_jours: 45, delai_intervention: null, conditions_paiement: null, penalites_retard: 'BCE + 10', mention_dechets: null,
    })
  })

  it('durée entière de 1 à 365 jours, jamais décimale ni négative', () => {
    const v = valeursConditions(conditions(), profil)
    for (const ok of ['1', '365', ' 30 ']) expect(schemaConditions.safeParse({ ...v, duree: ok }).success).toBe(true)
    for (const ko of ['0', '366', '1000', '-1', '2.5', '30j', '']) expect(schemaConditions.safeParse({ ...v, duree: ko }).success).toBe(false)
    expect(schemaConditions.safeParse({ ...v, delai: 'x'.repeat(1001) }).success).toBe(false)
    expect(schemaConditions.safeParse({ ...v, mention_dechets: { propre: true, texte: '  ' } }).success).toBe(false)
  })

  it('brouillon : le profil comble les vides ; validé : seules les valeurs figées comptent (RG_05)', () => {
    const valeurs = (d: Devis, p?: typeof profil) => resumeConditions(d, p).map((l) => `${l.libelle}=${l.valeur}/${l.source}`)
    expect(valeurs(conditions(), profil)).toEqual([
      'Validité=30 jours/devis', 'Délai d’intervention=Non précisé/aucune', 'Conditions de paiement=À réception/profil',
      'Pénalités de retard=Aucune/aucune', 'Gestion des déchets=Déchetterie/profil',
    ])
    // Profil pas encore chargé : jamais « Aucune » à tort.
    expect(valeurs(conditions())[2]).toBe('Conditions de paiement=Reprise du profil/profil')
    const fige = conditions({ statut: 'VALIDE', duree_validite_jours: 1, date_validite: '2027-01-05', conditions_paiement: 'À 15 jours' })
    expect(valeurs(fige, profil)).toEqual([
      'Validité=1 jour, jusqu’au 05/01/2027/devis', 'Délai d’intervention=Non précisé/aucune', 'Conditions de paiement=À 15 jours/devis',
      'Pénalités de retard=Aucune/aucune', 'Gestion des déchets=Aucune/aucune',
    ])
  })
})
