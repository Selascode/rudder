import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { reponseApi } from '../test/rendu'
import { BandeauNotifications } from './BandeauNotifications'
import { BoutonSignalement } from './BoutonSignalement'

vi.mock('../api/client', () => ({
  api: { GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() },
}))

const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)

function enveloppe(element: React.ReactNode, chemin = '/accueil') {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  return render(
    <QueryClientProvider client={client}>
      <MemoryRouter initialEntries={[chemin]}>{element}</MemoryRouter>
    </QueryClientProvider>,
  )
}

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
})

describe('US-11 — BandeauNotifications', () => {
  it('affiche un bandeau pour une dictée prête non vue et acquitte à la fermeture', async () => {
    const demande = {
      id: 'dem-1',
      idempotency_key: 'k-1',
      type_source: 'VOCAL',
      statut: 'PRET',
      nb_tentatives: 0,
      erreur_message: null,
      created_at: '2026-12-06T12:00:00Z',
      updated_at: '2026-12-06T12:00:10Z',
      devis_id: 'dev-1',
      notification_vue_le: null,
    }
    GET.mockResolvedValue(reponseApi(200, [demande]) as never)
    POST.mockResolvedValue(reponseApi(200, { ...demande, notification_vue_le: '2026-12-06T12:01:00Z' }) as never)

    enveloppe(<BandeauNotifications />)
    expect(await screen.findByText(/Votre devis dicté est prêt à vérifier/i)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Vérifier' })).toHaveAttribute('href', '/devis/dev-1/revision/1')

    await userEvent.click(screen.getByRole('button', { name: 'Fermer la notification' }))
    await waitFor(() => {
      expect(screen.queryByText(/Votre devis dicté est prêt à vérifier/i)).not.toBeInTheDocument()
    })
    expect(POST).toHaveBeenCalledWith('/demandes/{demande_id}/notification-vue', {
      params: { path: { demande_id: 'dem-1' } },
    })
  })

  it('ne réaffiche pas une dictée déjà vue', async () => {
    GET.mockResolvedValue(
      reponseApi(200, [
        {
          id: 'dem-2',
          idempotency_key: 'k-2',
          type_source: 'ECRIT',
          statut: 'ERREUR',
          nb_tentatives: 1,
          erreur_message: 'Erreur',
          created_at: '2026-12-06T12:00:00Z',
          updated_at: '2026-12-06T12:00:10Z',
          devis_id: null,
          notification_vue_le: '2026-12-06T12:05:00Z',
        },
      ]) as never,
    )

    enveloppe(<BandeauNotifications />)
    await waitFor(() => {
      expect(screen.queryByRole('status')).not.toBeInTheDocument()
    })
  })
})

describe('US-12 — BoutonSignalement', () => {
  it('envoie un signalement avec objet et commentaire puis affiche la confirmation', async () => {
    POST.mockResolvedValue(
      reponseApi(201, {
        id: 'sig-1',
        demande_source_id: 'dem-9',
        objet: 'QUANTITE',
        commentaire: '20 m² au lieu de 2 m²',
        created_at: '2026-12-06T12:10:00Z',
      }) as never,
    )

    enveloppe(<BoutonSignalement demandeId="dem-9" />)
    await userEvent.click(screen.getByRole('button', { name: /Signaler une erreur/i }))
    await userEvent.click(screen.getByLabelText(/Quantité ou unité fausse/i))
    await userEvent.type(screen.getByLabelText(/Commentaire/i), '20 m² au lieu de 2 m²')
    await userEvent.click(screen.getByRole('button', { name: 'Envoyer' }))

    expect(await screen.findByText(/votre signalement a bien été transmis/i)).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/demandes/{demande_id}/signalements', {
      params: { path: { demande_id: 'dem-9' } },
      body: { objet: 'QUANTITE', commentaire: '20 m² au lieu de 2 m²' },
    })
  })
})
