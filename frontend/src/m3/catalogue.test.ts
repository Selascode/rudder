import { describe, expect, it } from 'vitest'
import { formaterEuros, prixSaisie, prixTexte } from '../montants'
import { CODES_METIER, CODES_TYPE, CODES_UNITE, corpsPrestation, METIERS, schemaPrestation, TYPES_LIGNE, UNITES, uniteCourte } from './catalogue'

const valide = { designation: 'Pose de carrelage', type_ligne: 'MAIN_OEUVRE', unite: 'M2', prix: '45,50', metier: '', alias: [] as string[] }

describe('schéma de prestation (Zod)', () => {
  it('accepte une prestation sans prix : « à renseigner », jamais de prix par défaut (RG_02)', () => {
    const v = schemaPrestation.parse({ ...valide, prix: '  ' })
    expect(corpsPrestation(v).prix_unitaire_ht).toBeNull()
  })

  it.each([
    ['45', '45'],
    ['45,5', '45.5'],
    ['45.50', '45.50'],
    ['1 900,00', '1900.00'],
    ['0', '0'],
    ['99999999,99', '99999999.99'],
  ])('envoie le prix « %s » en TEXTE « %s » (RG_03)', (saisie, attendu) => {
    const corps = corpsPrestation(schemaPrestation.parse({ ...valide, prix: saisie }))
    expect(corps.prix_unitaire_ht).toBe(attendu)
    expect(typeof corps.prix_unitaire_ht).toBe('string')
  })

  it.each(['-1', '-0,01', '45,555', '1e3', 'NaN', '45 €', '123456789', 'abc', '4,5,6'])('refuse le prix « %s »', (prix) => {
    const r = schemaPrestation.safeParse({ ...valide, prix })
    expect(r.success).toBe(false)
    expect(r.error?.issues[0]?.path).toEqual(['prix'])
  })

  it.each([
    ['designation', '   ', 'Saisissez une désignation.'],
    ['designation', 'x'.repeat(256), '255 caractères maximum.'],
    ['type_ligne', 'PRESTATION', 'Choisissez un type de ligne.'],
    ['type_ligne', undefined, 'Choisissez un type de ligne.'],
    ['unite', 'CM', 'Choisissez une unité.'],
    ['unite', '', 'Choisissez une unité.'],
  ])('refuse %s = %j', (champ, valeur, message) => {
    const r = schemaPrestation.safeParse({ ...valide, [champ]: valeur })
    expect(r.error?.issues.map((i) => [i.path[0], i.message])).toEqual([[champ, message]])
  })

  it('reprend exactement les types, unités et métiers du MPD, chacun avec son libellé', () => {
    expect([...CODES_TYPE].sort()).toEqual(Object.keys(TYPES_LIGNE).sort())
    expect([...CODES_UNITE].sort()).toEqual(Object.keys(UNITES).sort())
    expect([...CODES_METIER].sort()).toEqual(Object.keys(METIERS).sort())
    expect(CODES_UNITE).toHaveLength(10)
    expect(uniteCourte('M2')).toBe('m²')
    expect(uniteCourte('INCONNUE')).toBe('INCONNUE')
  })

  it('refuse plus de 20 alias vocaux sur une prestation', () => {
    const r = schemaPrestation.safeParse({ ...valide, alias: Array.from({ length: 21 }, (_, i) => `alias-${i}`) })
    expect(r.success).toBe(false)
    expect(r.error?.issues[0]?.path).toEqual(['alias'])
  })
})

describe('montants en texte', () => {
  it('met en forme la chaîne de l’API sans la convertir en nombre', () => {
    expect(formaterEuros('45.50')).toBe('45,50\u00a0€')
    expect(formaterEuros('1900.5')).toBe('1\u00a0900,50\u00a0€')
    expect(formaterEuros('12345678.90')).toBe('12\u00a0345\u00a0678,90\u00a0€')
    expect(formaterEuros('0.10')).toBe('0,10\u00a0€')
  })

  it('normalise la saisie et la reprend pour l’édition', () => {
    expect(prixTexte(' 1\u00a0900,5 ')).toBe('1900.5')
    expect(prixTexte('')).toBeNull()
    expect(prixSaisie('45.50')).toBe('45,50')
    expect(prixSaisie(null)).toBe('')
  })
})
