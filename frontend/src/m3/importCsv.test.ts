import { beforeEach, describe, expect, it } from 'vitest'
import { nombreEnTexte } from '../listes'
import { enregistrerRapport, lireRapport, nomRapport, type RapportImport, rapportCsv } from './importCsv'

const rapport = (surcharges: Partial<RapportImport> = {}): RapportImport => ({
  fichier: 'tarifs.csv',
  date: '2026-12-03T09:00:00.000Z',
  nb_importees: 2,
  nb_mises_a_jour: 1,
  erreurs: [{ numero_ligne: 4, motif_rejet: 'Unité inconnue « litre »' }],
  ...surcharges,
})

beforeEach(() => localStorage.clear())

describe('rapport d’erreurs (CSV)', () => {
  it('produit un CSV « ; » avec BOM, lisible par Excel', () => {
    expect(rapportCsv(rapport())).toBe('﻿ligne;motif_rejet\r\n4;Unité inconnue « litre »\r\n')
  })

  it('protège les séparateurs, les guillemets et les débuts de formule', () => {
    const erreurs = [
      { numero_ligne: 2, motif_rejet: 'Type inconnu « a;b »' },
      { numero_ligne: 3, motif_rejet: 'Prix "45"' },
      { numero_ligne: 5, motif_rejet: '=HYPERLINK("x")' },
    ]
    expect(rapportCsv(rapport({ erreurs })).split('\r\n').slice(1, 4)).toEqual(['2;"Type inconnu « a;b »"', '3;"Prix ""45"""', '5;"\'=HYPERLINK(""x"")"'])
  })

  it('nomme le rapport d’après le fichier importé', () => {
    expect(nomRapport('tarifs.CSV')).toBe('tarifs-erreurs.csv')
    expect(nomRapport('tarifs.xlsx')).toBe('tarifs-erreurs.csv')
    expect(nomRapport('tarifs 2027')).toBe('tarifs 2027-erreurs.csv')
  })
})

describe('dernier rapport gardé sur l’appareil (DEC-029)', () => {
  it('relit le rapport de la même entreprise seulement', () => {
    enregistrerRapport('e1', rapport())
    expect(lireRapport('e1')).toEqual(rapport())
    expect(lireRapport('e2')).toBeNull()
  })

  it('ignore un contenu illisible ou d’une autre forme', () => {
    localStorage.setItem('rudder.import-catalogue.e1', '{pas du json')
    expect(lireRapport('e1')).toBeNull()
    localStorage.setItem('rudder.import-catalogue.e1', JSON.stringify({ ...rapport(), erreurs: [{ numero_ligne: '4' }] }))
    expect(lireRapport('e1')).toBeNull()
  })
})

describe('compteurs de liste paginée', () => {
  it('signale qu’il en reste à charger, sinon donne le nombre exact', () => {
    expect(nombreEnTexte(200, 'prestation', 'prestations', true)).toBe('200 prestations ou plus')
    expect(nombreEnTexte(205, 'prestation', 'prestations', false)).toBe('205 prestations')
    expect(nombreEnTexte(200, 'client', 'clients')).toBe('200 clients ou plus') // liste non paginée : limite de l'API
    expect(nombreEnTexte(1, 'client', 'clients')).toBe('1 client')
  })
})
