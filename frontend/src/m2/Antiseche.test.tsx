import { act, render, screen, within } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { Antiseche, CADENCE_MS, REPERES } from './Antiseche'

describe('antisèche de la dictée (E08, DEC-050)', () => {
  beforeEach(() => vi.useFakeTimers())
  afterEach(() => vi.useRealTimers())

  const repere = (titre: string) => screen.getByText(titre).closest('li')

  it('apparaît à l’enregistrement et met en avant un repère après l’autre', () => {
    render(<Antiseche etat="enregistrement" />)
    const liste = screen.getByRole('region', { name: 'Pensez à dire' })
    expect(within(liste).getAllByRole('listitem').map((li) => li.textContent)).toEqual(REPERES.map((r) => `${r.titre}${r.exemple}`))
    expect(repere('Client')).toHaveAttribute('aria-current', 'true')
    act(() => void vi.advanceTimersByTime(CADENCE_MS))
    expect(repere('Travaux')).toHaveAttribute('aria-current', 'true')
    expect(repere('Client')).not.toHaveAttribute('aria-current')
    act(() => void vi.advanceTimersByTime(3 * CADENCE_MS))
    expect(repere('Client')).toHaveAttribute('aria-current', 'true') // reprend au début
  })

  it('en pause : reste affichée, plus rien ne défile', () => {
    render(<Antiseche etat="pause" />)
    expect(screen.getByRole('region', { name: 'Pensez à dire' })).toBeInTheDocument()
    act(() => void vi.advanceTimersByTime(2 * CADENCE_MS))
    expect(screen.queryByRole('listitem', { current: true })).not.toBeInTheDocument()
  })

  it('se replie à la fin de l’enregistrement (masquée aux lecteurs d’écran)', () => {
    const { rerender } = render(<Antiseche etat="enregistrement" />)
    rerender(<Antiseche etat="termine" />)
    expect(screen.queryByRole('region', { name: 'Pensez à dire' })).not.toBeInTheDocument()
    rerender(<Antiseche etat="repos" />)
    expect(screen.queryByRole('region', { name: 'Pensez à dire' })).not.toBeInTheDocument()
  })
})
