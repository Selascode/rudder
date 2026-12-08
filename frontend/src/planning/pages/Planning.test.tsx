import { screen, within } from '@testing-library/react'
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

const intervention = {
  id: 'i1',
  titre: 'Pose carrelage SDB',
  date_debut: '2026-12-08T08:00:00Z',
  date_fin: '2026-12-08T11:00:00Z',
  statut: 'PLANIFIEE' as const,
  notes: 'Code 1234',
  client_id: 'c1',
  client_nom: 'MARTIN Paul',
  chantier_id: 'ch1',
  chantier_libelle: 'Salle de bain',
  chantier_adresse: '14 av Jean Jaurès, Lyon',
  devis_id: null,
  created_at: '2026-12-08T07:00:00Z',
  updated_at: '2026-12-08T07:00:00Z',
}

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
})

describe('E22 — Agenda moderne & Google Agenda', () => {
  it('affiche la semaine, les liens Google Agenda / Itinéraire et permet de créer une intervention', async () => {
    GET.mockImplementation(
      getParChemin({
        '/me': { utilisateur: { prenom: 'Camille' }, entreprise: { profil_complet: true } },
        '/consentements': conditionsSignees,
        '/clients': [],
        '/interventions': [intervention],
      }) as never,
    )
    POST.mockResolvedValue({
      data: {
        ...intervention,
        id: 'i2',
        titre: 'Visite chantier',
        client_id: null,
        client_nom: null,
        chantier_id: null,
        chantier_libelle: null,
        chantier_adresse: null,
        notes: null,
      },
      response: { ok: true, status: 201 },
    } as never)

    rendreApplication('/planning', connecte)
    expect(await screen.findByText('Pose carrelage SDB')).toBeInTheDocument()
    expect(screen.getByText('MARTIN Paul')).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Jours de la semaine' })).toBeInTheDocument()

    // Lien Google Agenda prérempli sur la carte.
    const lienGoogle = screen.getByRole('link', { name: 'Google Agenda' })
    expect(lienGoogle.getAttribute('href')).toContain('https://calendar.google.com/calendar/render?action=TEMPLATE')
    expect(lienGoogle.getAttribute('href')).toContain('Pose+carrelage+SDB')

    // Lien itinéraire direct sur l'adresse du chantier.
    expect(screen.getByRole('link', { name: /Itinéraire vers 14 av Jean Jaurès/ })).toHaveAttribute(
      'href',
      expect.stringContaining('https://www.google.com/maps/search/'),
    )

    // Bascule en vue Mois.
    await userEvent.click(screen.getByRole('radio', { name: 'Mois' }))
    expect(screen.getByRole('group', { name: 'Calendrier du mois' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: /Nouvelle intervention/ }))
    await userEvent.type(screen.getByLabelText('Titre'), 'Visite chantier')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter au planning' }))
    expect(POST).toHaveBeenCalledWith(
      '/interventions',
      expect.objectContaining({
        body: expect.objectContaining({ titre: 'Visite chantier' }),
      }),
    )
  })

  it('ouvre la fenêtre Google Agenda et télécharge le fichier .ics', async () => {
    const creer = vi.fn(() => 'blob:ics')
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: creer, revokeObjectURL: vi.fn() }))
    const clic = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)

    GET.mockImplementation(
      getParChemin({
        '/me': { utilisateur: { prenom: 'Camille' }, entreprise: { profil_complet: true } },
        '/consentements': conditionsSignees,
        '/clients': [],
        '/interventions': [intervention],
        '/interventions/calendrier.ics': new Blob(['BEGIN:VCALENDAR']),
      }) as never,
    )

    rendreApplication('/planning', connecte)
    await screen.findByText('Pose carrelage SDB')
    await userEvent.click(screen.getByRole('button', { name: 'Google Agenda' }))
    const modale = await screen.findByRole('dialog', { name: 'Connecter à Google Agenda' })
    await userEvent.click(within(modale).getByRole('button', { name: /Télécharger le calendrier/ }))
    expect(await within(modale).findByText(/Fichier planning-rudder\.ics téléchargé/)).toBeInTheDocument()
    expect(within(modale).getByRole('link', { name: /Ouvrir l’import Google Agenda/ })).toHaveAttribute(
      'href',
      'https://calendar.google.com/calendar/r/settings/export',
    )
    expect(creer).toHaveBeenCalledOnce()
    clic.mockRestore()
    vi.unstubAllGlobals()
  })
})
