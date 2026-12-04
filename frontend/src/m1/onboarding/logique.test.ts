import { describe, expect, it } from 'vitest'
import type { components } from '../../api/schema'
import { delaiVersTexte, texteVersDelai } from './delaiPaiement'
import { pourcentageProfil } from './progression'
import { aujourdHuiParis, codeApeValide, dateFr, decennaleExpiree, decimalTexte, ibanValide, normaliserCodeApe, siretValide, tvaIntracomValide } from './validation'

describe('validation locale', () => {
  it('SIRET : clé de Luhn', () => {
    expect(siretValide('732 829 320 00074')).toBe(true)
    expect(siretValide('73282932000075')).toBe(false)
    expect(siretValide('1234')).toBe(false)
  })

  it('IBAN : clé modulo 97, espaces tolérés', () => {
    expect(ibanValide('FR76 3000 6000 0112 3456 7890 189')).toBe(true)
    expect(ibanValide('FR76 3000 6000 0112 3456 7890 188')).toBe(false)
  })

  it('TVA intracommunautaire : motif du backend', () => {
    expect(tvaIntracomValide('fr 12 345678901')).toBe(true)
    expect(tvaIntracomValide('12345')).toBe(false)
  })

  it('taux décimal transmis en texte, jamais en float', () => {
    expect(decimalTexte('5,5')).toBe('5.5')
    expect(decimalTexte('20')).toBe('20')
    expect(decimalTexte('2,125')).toBeNull()
  })
})

describe('délai de paiement', () => {
  it('fait l’aller-retour texte ↔ choix', () => {
    for (const d of [{ choix: 'reception', autre: '' }, { choix: '30', autre: '' }, { choix: '60', autre: '' }, { choix: 'autre', autre: '75' }] as const) {
      expect(texteVersDelai(delaiVersTexte(d))).toEqual(d)
    }
    expect(delaiVersTexte({ choix: 'autre', autre: ' 45 ' })).toBe('Paiement à 45 jours')
  })

  it('conserve tout autre texte à l’identique, sans le rapprocher d’un choix', () => {
    for (const libre of ['Selon devis', 'Paiement à 30 jours à réception de facture', 'Paiement à réception de facture', '30 % à la commande, solde à réception']) {
      expect(texteVersDelai(libre)).toEqual({ choix: 'autre', autre: libre })
      expect(delaiVersTexte(texteVersDelai(libre))).toBe(libre)
    }
    expect(texteVersDelai(null)).toEqual({ choix: '30', autre: '' })
  })
})

describe('progression du profil', () => {
  const vide = {
    nom_commercial: null, forme_juridique: null, siret: null, immatriculation_registre: null, adresse_siege: null,
    email_contact: null, telephone_contact: null, iban_rib: null, conditions_paiement_defaut: null, regime_tva: null,
    soumis_decennale: true, decennale_assureur: null, decennale_assureur_adresse: null, decennale_numero: null,
    decennale_zone: null, taux_tva_defaut: null, numero_tva_intracom: null, profil_complet: false,
  } as unknown as components['schemas']['EntrepriseOut']

  it('vaut 0 pour une entreprise vide et 100 quand l’API dit profil_complet', () => {
    expect(pourcentageProfil(vide)).toBe(0)
    expect(pourcentageProfil({ ...vide, profil_complet: true })).toBe(100)
  })

  it('ne compte pas la décennale ni la TVA quand elles ne s’appliquent pas', () => {
    const franchise = { ...vide, soumis_decennale: false, regime_tva: 'FRANCHISE_BASE', nom_commercial: 'Atelier' }
    expect(pourcentageProfil(franchise)).toBe(20) // 2 champs sur 10
  })
})

describe('code APE et décennale (DEC-018)', () => {
  it('normalise la saisie Insee et contrôle le format', () => {
    expect(normaliserCodeApe(' 43.22 a ')).toBe('4322A')
    expect(codeApeValide('43.22a')).toBe(true)
    expect(codeApeValide('4322')).toBe(false)
    expect(codeApeValide('4322AB')).toBe(false)
  })

  it('date du jour prise à Paris, pas en UTC', () => {
    // 31 décembre 23 h 30 UTC : déjà le 1er janvier à Paris.
    expect(aujourdHuiParis(new Date('2026-12-31T23:30:00Z'))).toBe('2027-01-01')
  })

  it('expirée seulement avant le jour même (« valable jusqu’au »)', () => {
    expect(decennaleExpiree('2026-12-01', '2026-12-02')).toBe(true)
    expect(decennaleExpiree('2026-12-02', '2026-12-02')).toBe(false)
    expect(decennaleExpiree('2026-12-03', '2026-12-02')).toBe(false)
    expect(decennaleExpiree('', '2026-12-02')).toBe(false)
  })

  it('formate une date ISO en français sans décalage de fuseau', () => {
    expect(dateFr('2027-12-31')).toBe('31/12/2027')
  })
})
