import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { BIENTOT, type IdBientot } from '../bientot'
import { Bientot } from './Bientot'

// Sources de l'application (hors tests) : chaque entrée du registre doit y être utilisée.
const sources = import.meta.glob<string>(['../**/*.tsx', '!../**/*.test.tsx'], { query: '?raw', import: 'default', eager: true })

describe('registre « Bientôt » (DEC-026)', () => {
  const ids = Object.keys(BIENTOT) as IdBientot[]

  it('décrit chaque élément : libellé, écran Figma et US ou version d’activation', () => {
    for (const id of ids) {
      const { libelle, ecran, activation } = BIENTOT[id]
      expect(libelle.trim(), id).not.toBe('')
      expect(ecran, id).toMatch(/^[EDB][0-9]{2}/) // écran mobile (E), PC (D) ou back-office (B) de la maquette
      expect(activation.trim(), id).not.toBe('')
    }
  })

  it('ne contient que des éléments affichés quelque part (sinon : retirer l’entrée)', () => {
    const code = Object.values(sources).join('\n')
    const inutilises = ids.filter((id) => !code.includes(`id="${id}"`))
    expect(inutilises).toEqual([])
  })
})

describe('<Bientot>', () => {
  it('grise la structure avec le badge, sans action ni lien, libellé « Bientôt disponible »', async () => {
    render(<Bientot id="e03.sirene" icone="document" sousTitre="Préremplissage automatique" />)
    const groupe = screen.getByRole('group', { name: 'Remplissage depuis le registre officiel : Bientôt disponible' })
    expect(groupe).toHaveAttribute('aria-disabled', 'true')
    expect(groupe).toHaveClass('text-secondary', 'bg-bg', 'cursor-not-allowed')
    expect(within(groupe).getByText('Bientôt')).toBeVisible()
    expect(within(groupe).getByText('Remplissage depuis le registre officiel')).toBeVisible()
    expect(within(groupe).queryAllByRole('button')).toEqual([])
    expect(within(groupe).queryAllByRole('link')).toEqual([])
    await userEvent.click(groupe) // aucune erreur, aucun effet
  })

  it.each(['bloc', 'bouton', 'pastille'] as const)('forme « %s » : zone de 48 px minimum', (forme) => {
    render(<Bientot id="e15.planifier" forme={forme} />)
    const groupe = screen.getByRole('group', { name: 'Planifier le chantier : Bientôt disponible' })
    expect(groupe.className).toMatch(/\b(min-h-12|min-h-14|h-12|h-14)\b/)
  })
})
