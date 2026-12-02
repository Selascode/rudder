import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { rendreApplication, reponseApi } from '../../test/rendu'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn() } }))
const POST = vi.mocked(api.POST)
beforeEach(() => POST.mockReset())

describe('E01 — lien « Mot de passe oublié ? »', () => {
  it('mène à E25', async () => {
    const { routeur } = rendreApplication('/connexion')
    await userEvent.click(screen.getByRole('link', { name: 'Mot de passe oublié ?' }))
    expect(routeur.state.location.pathname).toBe('/mot-de-passe-oublie')
  })
})

describe('E25 — Mot de passe oublié', () => {
  it('affiche la réponse neutre de l’API', async () => {
    POST.mockResolvedValue(reponseApi(200, { message: 'Si un compte existe pour cet email, un lien de réinitialisation a été envoyé.' }) as never)
    rendreApplication('/mot-de-passe-oublie')
    await userEvent.type(screen.getByLabelText('Email'), 'camille@exemple.fr')
    await userEvent.click(screen.getByRole('button', { name: 'Recevoir le lien' }))
    expect(await screen.findByText(/un lien de réinitialisation a été envoyé/)).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/auth/forgot-password', { body: { email: 'camille@exemple.fr' } })
  })
})

describe('E26 — Nouveau mot de passe', () => {
  it('refuse deux mots de passe différents sans appeler l’API', async () => {
    rendreApplication('/reinitialisation-mot-de-passe?token=abc')
    await userEvent.type(screen.getByLabelText('Nouveau mot de passe'), 'une-phrase-de-passe-solide')
    await userEvent.type(screen.getByLabelText('Confirmer le mot de passe'), 'autre-chose-entierement')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le mot de passe' }))
    expect(await screen.findByText('Les deux mots de passe ne correspondent pas.')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('envoie le jeton et le nouveau mot de passe, puis confirme', async () => {
    POST.mockResolvedValue(reponseApi(200, { message: 'ok' }) as never)
    rendreApplication('/reinitialisation-mot-de-passe?token=abc')
    await userEvent.type(screen.getByLabelText('Nouveau mot de passe'), 'une-phrase-de-passe-solide')
    await userEvent.type(screen.getByLabelText('Confirmer le mot de passe'), 'une-phrase-de-passe-solide')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le mot de passe' }))
    expect(await screen.findByRole('heading', { name: /Mot de passe\s*modifié/ })).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/auth/reset-password', { body: { token: 'abc', nouveau_mot_de_passe: 'une-phrase-de-passe-solide' } })
  })

  it('propose un nouveau lien si le jeton est expiré (400)', async () => {
    POST.mockResolvedValue(reponseApi(400, { detail: 'Lien expiré ou invalide' }) as never)
    rendreApplication('/reinitialisation-mot-de-passe?token=perime')
    await userEvent.type(screen.getByLabelText('Nouveau mot de passe'), 'une-phrase-de-passe-solide')
    await userEvent.type(screen.getByLabelText('Confirmer le mot de passe'), 'une-phrase-de-passe-solide')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer le mot de passe' }))
    expect(await screen.findByText(/Ce lien a expiré ou a déjà servi/)).toBeInTheDocument()
    await waitFor(() => expect(screen.getAllByRole('link', { name: 'Demander un nouveau lien' }).length).toBeGreaterThan(0))
  })

  it('signale immédiatement un lien sans jeton', () => {
    rendreApplication('/reinitialisation-mot-de-passe')
    expect(screen.getByText(/Ce lien a expiré ou a déjà servi/)).toBeInTheDocument()
  })
})
