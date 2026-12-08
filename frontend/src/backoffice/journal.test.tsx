import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reponseApi } from '../test/rendu'
import { apiBo } from './api/client'
import { TAILLE_PAGE_JOURNAL } from './requetes'
import { rendreBackoffice } from './test/rendu'

vi.mock('./api/client', async (original) => ({
  ...(await original<typeof import('./api/client')>()),
  apiBo: { GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), PUT: vi.fn() },
}))
const GET = vi.mocked(apiBo.GET)

const entree = (n: number, extra: Record<string, unknown> = {}) => ({
  id: `j-${n}`,
  entreprise_id: 'ent-1',
  nom_commercial: 'Bâti-Rhône SARL',
  acteur_type: 'EQUIPE',
  acteur: 'Léa M.',
  action: 'CHANGEMENT_ABONNEMENT',
  details: { ancien_statut: 'ACTIF', nouveau_statut: 'SUSPENDU', motif: 'facture impayée' },
  horodatage: `2026-11-28T08:${String(59 - (n % 60)).padStart(2, '0')}:00Z`,
  ...extra,
})

interface Options {
  params?: { query?: { acteur_type?: string; avant?: string } }
}

beforeEach(() => GET.mockReset())

describe('B03 — Journal d’administration', () => {
  it('entrées décrites en clair, détail de l’entrée choisie et recherche active', async () => {
    GET.mockImplementation(((chemin: string) =>
      Promise.resolve(
        chemin === '/admin/notifications'
          ? reponseApi(200, { non_lues: 0, notifications: [] })
          : reponseApi(200, [entree(1), entree(2, { action: 'PURGE_RGPD', acteur_type: 'SYSTEME', acteur: null, details: { audios: 3 } })]),
      )) as never)
    rendreBackoffice('/journal')
    const tableau = await screen.findByRole('table')
    expect(within(tableau).getByText('Abonnement suspendu')).toBeInTheDocument()
    expect(within(tableau).getByText('Purge RGPD des dictées')).toBeInTheDocument()
    const panneau = screen.getByRole('region', { name: 'Entrée du journal' })
    expect(within(panneau).getByText('ACTIF → SUSPENDU · motif : facture impayée')).toBeInTheDocument()
    expect(within(panneau).getByText('Entrée non modifiable')).toBeInTheDocument()
    expect(screen.getByRole('searchbox', { name: 'Rechercher dans le journal' })).toBeInTheDocument()
    await userEvent.click(within(tableau).getByRole('button', { name: /Purge RGPD/ }))
    expect(within(panneau).getByText('3 audios effacé(s)')).toBeInTheDocument()
  })

  it('filtre par acteur côté API', async () => {
    GET.mockImplementation(((chemin: string) =>
      Promise.resolve(
        chemin === '/admin/notifications'
          ? reponseApi(200, { non_lues: 0, notifications: [] })
          : reponseApi(200, [entree(1)]),
      )) as never)
    rendreBackoffice('/journal')
    await screen.findByRole('table')
    await userEvent.click(screen.getByRole('radio', { name: 'Système' }))
    await vi.waitFor(() =>
      expect(GET).toHaveBeenCalledWith('/admin/journal', { params: { query: { acteur_type: 'SYSTEME', q: undefined, avant: undefined, limite: TAILLE_PAGE_JOURNAL } } }),
    )
  })

  it('« Afficher plus » demande les entrées antérieures à la dernière lue', async () => {
    const page1 = Array.from({ length: TAILLE_PAGE_JOURNAL }, (_, i) => entree(i, { id: `p1-${i}` }))
    GET.mockImplementation(((chemin: string, options?: Options) =>
      Promise.resolve(
        chemin === '/admin/notifications'
          ? reponseApi(200, { non_lues: 0, notifications: [] })
          : reponseApi(200, options?.params?.query?.avant ? [entree(99, { id: 'p2-0', action: 'LOGO_PILOTE' })] : page1),
      )) as never)
    rendreBackoffice('/journal')
    await userEvent.click(await screen.findByRole('button', { name: 'Afficher plus' }))
    expect(await screen.findByText('Logo déposé')).toBeInTheDocument()
    expect(GET).toHaveBeenCalledWith('/admin/journal', { params: { query: { acteur_type: undefined, q: undefined, avant: page1.at(-1)?.horodatage, limite: TAILLE_PAGE_JOURNAL } } })
    expect(screen.queryByRole('button', { name: 'Afficher plus' })).not.toBeInTheDocument()
  })

  it('exporte le CSV aux filtres de l’écran', async () => {
    const creer = vi.fn(() => 'blob:journal')
    vi.stubGlobal('URL', Object.assign(URL, { createObjectURL: creer, revokeObjectURL: vi.fn() }))
    const clic = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)
    GET.mockImplementation(((chemin: string) =>
      Promise.resolve(
        chemin === '/admin/journal/export'
          ? reponseApi(200, new Blob(['horodatage;action']))
          : chemin === '/admin/notifications'
            ? reponseApi(200, { non_lues: 0, notifications: [] })
            : reponseApi(200, [entree(1)]),
      )) as never)
    rendreBackoffice('/journal')
    await screen.findByRole('table')
    await userEvent.click(screen.getByRole('radio', { name: 'Équipe' }))
    await userEvent.click(screen.getByRole('button', { name: /Exporter le journal/ }))
    await vi.waitFor(() => expect(clic).toHaveBeenCalledOnce())
    expect(GET).toHaveBeenCalledWith('/admin/journal/export', { params: { query: { acteur_type: 'EQUIPE', q: undefined } }, parseAs: 'blob' })
    expect(creer).toHaveBeenCalledOnce()
    clic.mockRestore()
    vi.unstubAllGlobals()
  })
})
