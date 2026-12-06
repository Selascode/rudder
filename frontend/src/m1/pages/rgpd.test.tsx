import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { conditionsSignees, getParChemin, jetonDeTest, rendreApplication, reponseApi } from '../../test/rendu'

vi.mock('../../api/client', () => ({
  api: { GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), PUT: vi.fn(), DELETE: vi.fn() },
}))

const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const connecte = { statut: 'connecte' as const, accessToken: jetonDeTest(), deconnecter: vi.fn() }

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
  connecte.deconnecter.mockReset()
})

describe('US-46 — E29 export ZIP et suppression de compte', () => {
  it('télécharge l’archive ZIP des données', async () => {
    const createUrl = vi.spyOn(URL, 'createObjectURL').mockReturnValue('blob:export')
    const revokeUrl = vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => undefined)
    const clic = vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(() => undefined)

    GET.mockImplementation(((chemin: string) => {
      if (chemin === '/me/export') return Promise.resolve(reponseApi(200, new Blob(['PK'], { type: 'application/zip' })))
      return getParChemin({ '/consentements': conditionsSignees })(chemin)
    }) as never)

    rendreApplication('/confidentialite', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Exporter mes données/ }))
    expect(await screen.findByText(/Archive téléchargée/i)).toBeInTheDocument()
    expect(createUrl).toHaveBeenCalled()
    expect(clic).toHaveBeenCalled()
    expect(revokeUrl).toHaveBeenCalledWith('blob:export')

    createUrl.mockRestore()
    revokeUrl.mockRestore()
    clic.mockRestore()
  })

  it('exige le mot de passe et SUPPRIMER puis clôture et déconnecte', async () => {
    GET.mockImplementation(getParChemin({ '/consentements': conditionsSignees }) as never)
    POST.mockResolvedValue(reponseApi(200, { message: 'Compte clôturé' }) as never)

    const { routeur } = rendreApplication('/confidentialite', connecte)
    await userEvent.click(await screen.findByRole('button', { name: /Supprimer mon compte/ }))
    const bouton = screen.getByRole('button', { name: 'Clôturer définitivement' })
    expect(bouton).toBeDisabled()

    await userEvent.type(screen.getByLabelText('Mot de passe actuel'), 'MonMotDePasse!2026')
    await userEvent.type(screen.getByLabelText('Tapez SUPPRIMER pour confirmer'), 'SUPPRIMER')
    expect(bouton).toBeEnabled()
    await userEvent.click(bouton)

    await waitFor(() =>
      expect(POST).toHaveBeenCalledWith('/me/cloturer', {
        body: { mot_de_passe: 'MonMotDePasse!2026', confirmation: 'SUPPRIMER' },
      }),
    )
    expect(connecte.deconnecter).toHaveBeenCalled()
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/connexion'))
  })
})
