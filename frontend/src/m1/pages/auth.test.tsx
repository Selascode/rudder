import { screen, waitFor } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { conditionsSignees, getParChemin, rendreApplication, reponseApi } from '../../test/rendu'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn() } }))
const POST = vi.mocked(api.POST)
const GET = vi.mocked(api.GET)

beforeEach(() => {
  POST.mockReset()
  GET.mockReset()
})

describe('E02 — Inscription', () => {
  it('bloque un formulaire invalide sans appeler l’API', async () => {
    rendreApplication('/inscription')
    await userEvent.type(screen.getByLabelText('Email professionnel'), 'pas-un-email')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'court')
    await userEvent.click(screen.getByRole('button', { name: 'Créer mon compte' }))
    expect(await screen.findByText('Saisissez une adresse email valide.')).toBeInTheDocument()
    expect(screen.getByText('10 caractères minimum.')).toBeInTheDocument()
    expect(screen.getByText('Acceptez les conditions pour créer votre compte.')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('envoie les deux acceptations et mène à E23', async () => {
    POST.mockResolvedValue(reponseApi(201, { message: 'ok' }))
    const { routeur } = rendreApplication('/inscription')
    await userEvent.type(screen.getByLabelText('Prénom'), 'Camille')
    await userEvent.type(screen.getByLabelText('Email professionnel'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'motdepasse-solide-1')
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Créer mon compte' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/verification-envoyee'))
    expect(POST).toHaveBeenCalledWith('/auth/register', {
      body: {
        email: 'camille@exemple.fr',
        password: 'motdepasse-solide-1',
        prenom: 'Camille',
        nom: null,
        accepte_cgu: true,
        accepte_politique_confidentialite: true,
      },
    })
    expect(routeur.state.location.search).toBe('?email=camille%40exemple.fr')
  })

  it('affiche la robustesse en texte, sans bloquer un mot de passe faible mais assez long', async () => {
    POST.mockResolvedValue(reponseApi(201, { message: 'ok' }))
    const { routeur } = rendreApplication('/inscription')
    await userEvent.type(screen.getByLabelText('Email professionnel'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'password123')
    expect(await screen.findByText('Robustesse : Faible', {}, { timeout: 3000 })).toBeInTheDocument()
    expect(screen.getByText(/Allongez-le ou évitez les mots courants/).closest('[aria-live]')).toHaveAttribute('aria-live', 'polite')
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Créer mon compte' }))
    // 11 caractères : la règle backend (10 à 128) est respectée, la jauge ne bloque pas.
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/verification-envoyee'))
  })

  it('affiche l’erreur 409 sous le champ email', async () => {
    POST.mockResolvedValue(reponseApi(409, { detail: 'Un compte existe déjà pour cet email' }))
    rendreApplication('/inscription')
    await userEvent.type(screen.getByLabelText('Email professionnel'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'motdepasse-solide-1')
    await userEvent.click(screen.getByRole('checkbox'))
    await userEvent.click(screen.getByRole('button', { name: 'Créer mon compte' }))
    expect(await screen.findByText('Un compte existe déjà pour cet email')).toBeInTheDocument()
  })
})

describe('E01 — Connexion', () => {
  it('enregistre le jeton et ouvre l’accueil', async () => {
    POST.mockResolvedValue(reponseApi(200, { access_token: 'jeton', token_type: 'bearer' }))
    GET.mockImplementation(getParChemin({ '/me': { utilisateur: { prenom: 'Camille' }, entreprise: { nom_commercial: 'Atelier', profil_complet: true } }, '/consentements': conditionsSignees }) as never)
    // Session déjà « connectée » : la fausse session ne change pas d'état à l'appel de connecter().
    const { routeur, session } = rendreApplication('/connexion', { statut: 'connecte' })
    await userEvent.type(screen.getByLabelText('Email'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'motdepasse-solide-1')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    await waitFor(() => expect(session.connecter).toHaveBeenCalledWith('jeton'))
    expect(routeur.state.location.pathname).toBe('/accueil')
    expect(await screen.findByRole('heading', { name: 'Bonjour Camille' })).toBeInTheDocument()
  })

  it('propose un nouveau lien si l’email n’est pas vérifié (403)', async () => {
    POST.mockResolvedValue(reponseApi(403, { detail: 'Adresse email non vérifiée' }))
    rendreApplication('/connexion')
    await userEvent.type(screen.getByLabelText('Email'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'motdepasse-solide-1')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    const lien = await screen.findByRole('link', { name: 'Recevoir un nouveau lien' })
    expect(lien).toHaveAttribute('href', '/lien-expire?email=camille%40exemple.fr')
  })

  it('reste générique sur des identifiants faux (401)', async () => {
    POST.mockResolvedValue(reponseApi(401, { detail: 'Identifiants invalides' }))
    rendreApplication('/connexion')
    await userEvent.type(screen.getByLabelText('Email'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'mauvais')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByText('Email ou mot de passe incorrect.')).toBeInTheDocument()
  })

  it('affiche le délai d’attente après trop d’essais (429)', async () => {
    const detail = 'Trop de tentatives de connexion. Réessayez dans 12 minutes.'
    POST.mockResolvedValue(reponseApi(429, { detail }))
    rendreApplication('/connexion')
    await userEvent.type(screen.getByLabelText('Email'), 'camille@exemple.fr')
    await userEvent.type(screen.getByLabelText('Mot de passe'), 'mauvais')
    await userEvent.click(screen.getByRole('button', { name: 'Se connecter' }))
    expect(await screen.findByText(detail)).toBeInTheDocument()
  })
})

describe('Vérification de l’email', () => {
  it('n’envoie le jeton qu’une seule fois, même en StrictMode', async () => {
    POST.mockResolvedValue(reponseApi(200, { message: 'ok' }))
    rendreApplication('/verification-email?token=abc')
    expect(await screen.findByRole('link', { name: 'Se connecter' })).toBeInTheDocument()
    expect(POST).toHaveBeenCalledTimes(1)
    expect(POST).toHaveBeenCalledWith('/auth/verify-email', { body: { token: 'abc' } })
  })

  it('renvoie vers E24 si le lien est expiré', async () => {
    POST.mockResolvedValue(reponseApi(400, { detail: 'Lien expiré ou invalide' }))
    const { routeur } = rendreApplication('/verification-email?token=perime')
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/lien-expire'))
  })
})

describe('E24 — Lien expiré', () => {
  it('affiche la réponse neutre de l’API après le renvoi', async () => {
    POST.mockResolvedValue(reponseApi(200, { message: 'Si un compte en attente de vérification existe pour cet email, un nouveau lien a été envoyé.' }))
    rendreApplication('/lien-expire?email=camille%40exemple.fr')
    expect(screen.getByLabelText('Adresse du compte')).toHaveValue('camille@exemple.fr')
    await userEvent.click(screen.getByRole('button', { name: 'Recevoir un nouveau lien' }))
    expect(await screen.findByText(/un nouveau lien a été envoyé/)).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/auth/resend-verification', { body: { email: 'camille@exemple.fr' } })
  })
})
