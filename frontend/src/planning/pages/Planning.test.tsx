import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { conditionsSignees, getParChemin, rendreApplication } from '../../test/rendu'

vi.mock('../../api/client', () => ({
  api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() },
}))
const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)

const connecte = { statut: 'connecte' as const }

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
})

describe('E22 — Planning', () => {
  it('liste les interventions et permet d’en créer une nouvelle', async () => {
    GET.mockImplementation(
      getParChemin({
        '/me': { utilisateur: { prenom: 'Camille' }, entreprise: { profil_complet: true } },
        '/consentements': conditionsSignees,
        '/clients': [],
        '/interventions': [
          {
            id: 'i1',
            titre: 'Pose carrelage SDB',
            date_debut: '2026-12-08T08:00:00Z',
            date_fin: '2026-12-08T11:00:00Z',
            statut: 'PLANIFIEE',
            notes: 'Code 1234',
            client_id: 'c1',
            client_nom: 'MARTIN Paul',
            chantier_id: 'ch1',
            chantier_libelle: 'Salle de bain',
            chantier_adresse: '14 av Jean Jaurès, Lyon',
            devis_id: null,
            created_at: '2026-12-08T07:00:00Z',
            updated_at: '2026-12-08T07:00:00Z',
          },
        ],
      }) as never,
    )
    POST.mockResolvedValue({
      data: {
        id: 'i2',
        titre: 'Visite chantier',
        date_debut: '2026-12-08T14:00:00Z',
        date_fin: '2026-12-08T15:00:00Z',
        statut: 'PLANIFIEE',
        notes: null,
        client_id: null,
        client_nom: null,
        chantier_id: null,
        chantier_libelle: null,
        chantier_adresse: null,
        devis_id: null,
        created_at: '2026-12-08T07:00:00Z',
        updated_at: '2026-12-08T07:00:00Z',
      },
      response: { ok: true, status: 201 },
    } as never)

    rendreApplication('/planning', connecte)
    expect(await screen.findByText('Pose carrelage SDB')).toBeInTheDocument()
    expect(screen.getByText('MARTIN Paul')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /Nouvelle intervention/ }))
    await userEvent.type(screen.getByLabelText('Titre'), 'Visite chantier')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter au planning' }))
    expect(POST).toHaveBeenCalledWith('/interventions', expect.objectContaining({
      body: expect.objectContaining({ titre: 'Visite chantier' }),
    }))
  })
})
