import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { act, render, screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { MemoryRouter } from 'react-router'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { apiBo, jetonEquipe } from './api/client'
import { Connexion } from './pages/Connexion'
import { FournisseurEquipe, useSessionEquipe } from './session'

const BASE = 'http://bo.test/bo-api'
const repondre = (statut: number, corps: unknown = {}) =>
  vi.fn((_requete: Request) => Promise.resolve(new Response(JSON.stringify(corps), { status: statut, headers: { 'Content-Type': 'application/json' } })))

afterEach(() => {
  jetonEquipe.effacer()
  vi.restoreAllMocks()
  vi.useRealTimers()
})

describe('client du back-office (jeton en mémoire)', () => {
  it('envoie le jeton de l’équipe et ferme la session sur un 401', async () => {
    const expiration = vi.fn()
    const desabonner = jetonEquipe.ecouterExpiration(expiration)
    jetonEquipe.definir('jeton-equipe')
    const fetch = repondre(401, { detail: 'Session expirée' })
    await apiBo.GET('/admin/moi', { baseUrl: BASE, fetch })
    expect(fetch.mock.calls[0]?.[0].headers.get('Authorization')).toBe('Bearer jeton-equipe')
    expect(jetonEquipe.lire()).toBeNull()
    expect(expiration).toHaveBeenCalledOnce()
    desabonner()
  })

  it('un 401 de la connexion (mauvais code) ne déclenche pas de fin de session', async () => {
    const expiration = vi.fn()
    const desabonner = jetonEquipe.ecouterExpiration(expiration)
    jetonEquipe.definir('ancien')
    await apiBo.POST('/admin/connexion', { baseUrl: BASE, fetch: repondre(401), body: { email: 'a@b.fr', mot_de_passe: 'x', code_totp: '123456' } })
    expect(expiration).not.toHaveBeenCalled()
    desabonner()
  })

  it('n’écrit jamais le jeton dans le stockage du navigateur', async () => {
    jetonEquipe.definir('jeton-equipe')
    expect(localStorage.length).toBe(0)
    expect(sessionStorage.length).toBe(0)
  })
})

function Sonde() {
  const s = useSessionEquipe()
  return (
    <div>
      <p>{s.membre ? `connecté : ${s.membre.nom_affiche}` : 'déconnecté'}</p>
      {s.expiree && <p>expirée</p>}
      <button type="button" onClick={() => void s.connecter('jeton-equipe', 1800)}>connecter</button>
      <button type="button" onClick={s.deconnecter}>déconnecter</button>
    </div>
  )
}

describe('FournisseurEquipe', () => {
  beforeEach(() => {
    vi.spyOn(apiBo, 'GET').mockResolvedValue({ data: { id: 'm1', nom_affiche: 'Léa M.' }, error: undefined, response: new Response() } as never)
  })

  const monter = () =>
    render(
      <QueryClientProvider client={new QueryClient()}>
        <FournisseurEquipe>
          <Sonde />
        </FournisseurEquipe>
      </QueryClientProvider>,
    )

  it('ferme la session au bout de la durée du jeton (30 min) et l’annonce', async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true })
    monter()
    await userEvent.click(screen.getByRole('button', { name: 'connecter' }))
    expect(await screen.findByText('connecté : Léa M.')).toBeInTheDocument()
    expect(jetonEquipe.lire()).toBe('jeton-equipe')
    await act(() => vi.advanceTimersByTimeAsync(1800 * 1000))
    expect(screen.getByText('déconnecté')).toBeInTheDocument()
    expect(screen.getByText('expirée')).toBeInTheDocument()
    expect(jetonEquipe.lire()).toBeNull()
  })

  it('déconnexion volontaire : jeton effacé, pas de message d’expiration', async () => {
    monter()
    await userEvent.click(screen.getByRole('button', { name: 'connecter' }))
    await screen.findByText('connecté : Léa M.')
    await userEvent.click(screen.getByRole('button', { name: 'déconnecter' }))
    expect(screen.getByText('déconnecté')).toBeInTheDocument()
    expect(screen.queryByText('expirée')).not.toBeInTheDocument()
    expect(jetonEquipe.lire()).toBeNull()
  })
})

describe('Connexion de l’équipe', () => {
  it('affiche le délai d’attente après trop d’essais (429)', async () => {
    const detail = 'Trop de tentatives de connexion. Réessayez dans 12 minutes.'
    vi.spyOn(apiBo, 'POST').mockResolvedValue({ data: undefined, error: { detail }, response: new Response(null, { status: 429 }) })
    render(
      <QueryClientProvider client={new QueryClient()}>
        <FournisseurEquipe>
          <MemoryRouter>
            <Connexion />
          </MemoryRouter>
        </FournisseurEquipe>
      </QueryClientProvider>,
    )
    await userEvent.type(screen.getByLabelText('Email'), 'lea@rudder.example')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'motdepasse-solide-1')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByText(detail)).toBeInTheDocument()
  })
})
