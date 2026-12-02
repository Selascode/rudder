import { screen } from '@testing-library/react'
import { describe, expect, it, vi } from 'vitest'
import { rendreApplication } from '../test/rendu'

// Écran qui plante au rendu : le garde-fou doit afficher une page d'erreur, pas un écran blanc.
vi.mock('../m1/pages/Confidentialite', () => ({
  Confidentialite: () => {
    throw new Error('boum')
  },
}))

describe('Garde-fou (errorElement racine)', () => {
  it('affiche une page d’erreur lisible quand un écran plante', async () => {
    vi.spyOn(console, 'error').mockImplementation(() => {})
    vi.spyOn(console, 'warn').mockImplementation(() => {})
    rendreApplication('/confidentialite', { statut: 'connecte' })
    expect(await screen.findByRole('heading', { name: 'Une erreur est survenue' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Recharger la page' })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Retour à l’accueil' })).toHaveAttribute('href', '/accueil')
    expect(screen.getByText('boum')).toBeInTheDocument()
  })
})
