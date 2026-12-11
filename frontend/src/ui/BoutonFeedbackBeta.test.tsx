import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { reponseApi } from '../test/rendu'
import { BoutonFeedbackBeta } from './BoutonFeedbackBeta'

vi.mock('../api/client', () => ({
  api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() },
}))
const POST = vi.mocked(api.POST)

beforeEach(() => {
  POST.mockReset()
})

describe('BoutonFeedbackBeta', () => {
  it('ouvre la modale, valide le message et envoie le retour avec le contexte', async () => {
    POST.mockResolvedValue(
      reponseApi(201, {
        id: 'fb-1',
        categorie: 'BUG',
        note: 4,
        page: '/devis',
        plateforme: 'web',
        viewport: '1024x768',
        message: 'Le bouton PDF pourrait être plus visible.',
        created_at: '2026-12-11T12:00:00Z',
      }) as never,
    )

    render(
      <MemoryRouter initialEntries={['/devis']}>
        <BoutonFeedbackBeta />
      </MemoryRouter>,
    )

    await userEvent.click(screen.getByRole('button', { name: 'Donner un avis bêta' }))
    expect(screen.getByRole('dialog', { name: 'Avis bêta' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))
    expect(await screen.findByText(/au moins 3 caractères/)).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()

    await userEvent.click(screen.getByRole('radio', { name: 'Bug' }))
    await userEvent.click(screen.getByRole('radio', { name: '4 sur 5' }))
    await userEvent.type(screen.getByLabelText('Votre retour'), 'Le bouton PDF pourrait être plus visible.')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))

    await waitFor(() =>
      expect(POST).toHaveBeenCalledWith('/feedback', {
        body: expect.objectContaining({
          categorie: 'BUG',
          note: 4,
          page: '/devis',
          plateforme: 'web',
          message: 'Le bouton PDF pourrait être plus visible.',
        }),
      }),
    )
    expect(await screen.findByText(/Merci pour votre retour/)).toBeInTheDocument()
  })
})
