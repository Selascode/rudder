import { render, screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { describe, expect, it } from 'vitest'
import { BIENTOT } from '../bientot'
import { Bientot } from './Bientot'

describe('registre « Bientôt » (DEC-026, DEC-059)', () => {
  it('ne contient plus aucune fonctionnalité en attente', () => {
    expect(Object.keys(BIENTOT)).toEqual([])
  })
})

describe('<Bientot>', () => {
  it('grise la structure avec le badge, sans action ni lien, libellé « Bientôt disponible »', async () => {
    render(<Bientot id="Exemple" icone="document" sousTitre="Sous-titre de démonstration" />)
    const groupe = screen.getByRole('group', { name: 'Exemple : Bientôt disponible' })
    expect(groupe).toHaveAttribute('aria-disabled', 'true')
    expect(groupe).toHaveAttribute('data-bientot', 'Exemple')
    expect(within(groupe).getByText('Bientôt')).toBeVisible()
    expect(within(groupe).getByText('Exemple')).toBeVisible()
    expect(within(groupe).queryAllByRole('button')).toEqual([])
    expect(within(groupe).queryAllByRole('link')).toEqual([])
    await userEvent.click(groupe)
  })

  it.each(['bloc', 'bouton', 'pastille'] as const)('forme « %s » : zone de 48 px minimum', (forme) => {
    render(<Bientot id="Exemple" forme={forme} />)
    const groupe = screen.getByRole('group', { name: 'Exemple : Bientôt disponible' })
    expect(groupe.className).toMatch(/\b(min-h-12|min-h-14|h-12|h-14)\b/)
  })
})
