import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reponseApi } from '../test/rendu'
import { apiBo } from './api/client'
import { rendreBackoffice } from './test/rendu'

vi.mock('./api/client', async (original) => ({
  ...(await original<typeof import('./api/client')>()),
  apiBo: { GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), PUT: vi.fn() },
}))
const GET = vi.mocked(apiBo.GET)

beforeEach(() => GET.mockReset())

describe('Back-office — Retours bêta', () => {
  it('affiche les retours et filtre par catégorie', async () => {
    GET.mockImplementation(((chemin: string) =>
      Promise.resolve(
        chemin === '/admin/notifications'
          ? reponseApi(200, { non_lues: 0, notifications: [] })
          : reponseApi(200, [
              {
                id: 'fb-1',
                entreprise_id: 'ent-1',
                entreprise_nom: 'Atelier Martin',
                utilisateur_email: 'martin@exemple.fr',
                categorie: 'UX',
                note: 5,
                page: '/devis/nouveau',
                plateforme: 'ios',
                viewport: '390x844',
                message: 'Dictée rapide sur le terrain.',
                created_at: '2026-12-11T10:00:00Z',
              },
            ]),
      )) as never)

    rendreBackoffice('/feedbacks')

    expect(await screen.findByText('Dictée rapide sur le terrain.')).toBeInTheDocument()
    expect(screen.getByText(/Atelier Martin/)).toBeInTheDocument()
    expect(screen.getByText('IOS')).toBeInTheDocument()
    expect(screen.getByText('Note : 5/5')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('radio', { name: 'Bugs' }))
    await vi.waitFor(() =>
      expect(GET).toHaveBeenCalledWith('/admin/feedbacks', {
        params: { query: { categorie: 'BUG', limite: 100 } },
      }),
    )
  })
})
