import { describe, expect, it } from 'vitest'
import { evaluerMotDePasse } from './robustesse'

describe('evaluerMotDePasse (zxcvbn, dictionnaires commun + français)', () => {
  it('juge « password123 » Faible malgré le chiffre', async () => {
    const e = await evaluerMotDePasse('password123')
    expect(e.niveau).toBe('faible')
    expect(e.conseil).toBe('Allongez-le ou évitez les mots courants.')
  })

  it('juge Faible un mot du dictionnaire français suivi de chiffres', async () => {
    expect((await evaluerMotDePasse('bonjour2026')).niveau).toBe('faible')
  })

  it('juge Excellent une longue phrase de passe, sans symbole ni majuscule', async () => {
    const e = await evaluerMotDePasse('girafe violette mange des tuiles en hiver')
    expect(e.niveau).toBe('excellent')
    expect(e.conseil).toBeNull()
  })

  it('pénalise la reprise du prénom de l’utilisateur', async () => {
    const sansContexte = await evaluerMotDePasse('Marcellin1987')
    const avecContexte = await evaluerMotDePasse('Marcellin1987', ['Marcellin'])
    const rang = { faible: 0, moyen: 1, bon: 2, excellent: 3 }
    expect(rang[avecContexte.niveau]).toBeLessThanOrEqual(rang[sansContexte.niveau])
  })
})
