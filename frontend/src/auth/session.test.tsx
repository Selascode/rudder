import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { ajouterCapture, compterCaptures, viderCaptures } from '../m2/file'
import { reponseApi } from '../test/rendu'
import { useSession } from './contexte'
import { FournisseurSession } from './FournisseurSession'
import { definirJeton } from './jeton'

vi.mock('../api/client', () => ({ api: { POST: vi.fn() } }))
const POST = vi.mocked(api.POST)

function BoutonDeconnexion() {
  const { statut, deconnecter } = useSession()
  return (
    <button type="button" onClick={() => void deconnecter()}>
      {statut}
    </button>
  )
}

beforeEach(async () => {
  POST.mockReset()
  await viderCaptures()
})

describe('FournisseurSession — déconnexion', () => {
  it('révoque la session et efface les dictées restées sur le téléphone (DEC-040)', async () => {
    POST.mockResolvedValue(reponseApi(204, null) as never)
    await ajouterCapture({ type_source: 'ECRIT', texte: 'Texte non envoyé' })
    definirJeton('jeton')
    render(
      <QueryClientProvider client={new QueryClient()}>
        <FournisseurSession>
          <BoutonDeconnexion />
        </FournisseurSession>
      </QueryClientProvider>,
    )
    await userEvent.click(screen.getByRole('button', { name: 'connecte' }))
    expect(await screen.findByRole('button', { name: 'deconnecte' })).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/auth/logout')
    await vi.waitFor(async () => expect(await compterCaptures()).toBe(0))
  })
})
