import { screen } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { reponseApi } from '../test/rendu'
import { apiBo } from './api/client'
import { pilote, rendreBackoffice } from './test/rendu'

vi.mock('./api/client', async (original) => ({
  ...(await original<typeof import('./api/client')>()),
  apiBo: { GET: vi.fn(), POST: vi.fn(), PATCH: vi.fn(), PUT: vi.fn() },
}))
const POST = vi.mocked(apiBo.POST)
const PUT = vi.mocked(apiBo.PUT)

const cree = { pilote: pilote(9, { nom_commercial: 'Bâti-Rhône', en_attente_activation: true }), invitation_envoyee_a: 'marc@exemple.fr' }

beforeEach(() => {
  POST.mockReset()
  PUT.mockReset()
  vi.mocked(apiBo.GET).mockResolvedValue(reponseApi(200, []) as never)
})

async function remplirEtape1() {
  await userEvent.type(screen.getByLabelText('SIRET'), '812 345 678 00013')
  await userEvent.type(screen.getByLabelText('Nom commercial'), 'Bâti-Rhône')
  await userEvent.selectOptions(screen.getByLabelText('Forme juridique'), 'SARL')
  await userEvent.type(screen.getByLabelText('Code APE'), '43.33z')
}

async function remplirEtape2() {
  await userEvent.type(await screen.findByLabelText('Email de l’artisan'), 'marc@exemple.fr')
  await userEvent.type(screen.getByLabelText('Prénom (facultatif)'), 'Marc')
}

describe('B02 — Nouveau pilote', () => {
  it('étape 1 : bloque un SIRET invalide et un nom manquant, sans appel', async () => {
    rendreBackoffice('/pilotes/nouveau')
    await userEvent.type(screen.getByLabelText('SIRET'), '812 345 678 00012')
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    expect(await screen.findByText('SIRET invalide : 14 chiffres avec une clé de contrôle correcte.')).toBeInTheDocument()
    expect(screen.getByText('Champ obligatoire.')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Entreprise du pilote' })).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('crée le compte à l’étape 2, dépose le logo, puis importe le catalogue et charge un métier type', async () => {
    vi.mocked(apiBo.GET).mockImplementation(((chemin: string) =>
      Promise.resolve(
        chemin === '/admin/catalogue/metiers'
          ? reponseApi(200, [{ code: 'PLATRERIE', libelle: 'Plâtrerie / Isolation', description: 'BA13', nb_prestations: 9, exemples: [] }])
          : reponseApi(200, []),
      )) as never)
    POST.mockImplementation(((chemin: string) =>
      Promise.resolve(
        chemin === '/admin/pilotes'
          ? reponseApi(201, cree)
          : chemin === '/admin/pilotes/{entreprise_id}/catalogue-metier'
            ? reponseApi(200, { metier: 'PLATRERIE', libelle: 'Plâtrerie / Isolation', nb_ajoutees: 9, nb_deja_presentes: 0 })
            : reponseApi(200, { nb_importees: 86, nb_mises_a_jour: 0, erreurs: [{ numero_ligne: 4, motif_rejet: 'Unité inconnue' }] }),
      )) as never)
    PUT.mockResolvedValue(reponseApi(200, cree.pilote) as never)
    const { routeur } = rendreBackoffice('/pilotes/nouveau')
    expect(screen.getByRole('group', { name: 'Remplissage et vérification depuis le SIRET : Bientôt disponible' })).toBeInTheDocument()
    expect(screen.getByRole('group', { name: 'Enregistrer le brouillon : Bientôt disponible' })).toBeInTheDocument()
    const logo = new File(['png'], 'logo.png', { type: 'image/png' })
    await userEvent.upload(screen.getByLabelText('Importer'), logo)
    expect(screen.getByText('logo.png')).toBeInTheDocument()
    await remplirEtape1()
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await remplirEtape2()
    await userEvent.click(screen.getByRole('button', { name: 'Créer le compte et inviter' }))

    expect(await screen.findByText('Compte créé : invitation envoyée à marc@exemple.fr.')).toBeInTheDocument()
    expect(POST).toHaveBeenCalledWith('/admin/pilotes', {
      body: { email: 'marc@exemple.fr', prenom: 'Marc', nom: null, entreprise: { nom_commercial: 'Bâti-Rhône', siret: '81234567800013', forme_juridique: 'SARL', code_ape: '4333Z' } },
    })
    await vi.waitFor(() => expect(PUT).toHaveBeenCalledWith('/admin/pilotes/{entreprise_id}/logo', expect.objectContaining({ params: { path: { entreprise_id: 'ent-9' } } })))

    await userEvent.upload(screen.getByLabelText('Choisir le fichier'), new File(['a;b'], 'tarifs.csv', { type: 'text/csv' }))
    expect(await screen.findByText(/86 prestations importées · 1 ligne refusée/)).toBeInTheDocument()
    expect(screen.getByText('Ligne 4 : Unité inconnue')).toBeInTheDocument()

    // US-26 : chargement d'un catalogue type par métier sur le pilote (B02).
    await userEvent.selectOptions(await screen.findByLabelText('Métier du pilote'), 'PLATRERIE')
    await userEvent.click(screen.getByRole('button', { name: 'Charger ce métier' }))
    expect(POST).toHaveBeenCalledWith('/admin/pilotes/{entreprise_id}/catalogue-metier', {
      params: { path: { entreprise_id: 'ent-9' } },
      body: { metier: 'PLATRERIE' },
    })
    expect(await screen.findByText(/9 prestations ajoutées \(Plâtrerie \/ Isolation\)/)).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Terminer' }))
    expect(routeur.state.location.pathname + routeur.state.location.search).toBe('/pilotes?pilote=ent-9')
  })

  it('refuse un logo trop lourd ou au mauvais format sans le retenir', async () => {
    rendreBackoffice('/pilotes/nouveau')
    await userEvent.upload(screen.getByLabelText('Importer'), new File(['x'.repeat(10)], 'logo.gif', { type: 'image/gif' }), { applyAccept: false })
    expect(await screen.findByText('Format non pris en charge : PNG ou JPG uniquement.')).toBeInTheDocument()
    expect(screen.queryByText('logo.gif')).not.toBeInTheDocument()
  })

  it('erreur 422 sur le profil : retour à l’étape 1, message sous le champ', async () => {
    POST.mockResolvedValue(reponseApi(422, { detail: [{ loc: ['body', 'entreprise', 'code_ape'], msg: 'Code APE inconnu', type: 'value_error' }] }) as never)
    rendreBackoffice('/pilotes/nouveau')
    await remplirEtape1()
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await remplirEtape2()
    await userEvent.click(screen.getByRole('button', { name: 'Créer le compte et inviter' }))
    expect(await screen.findByText('Code APE inconnu')).toBeInTheDocument()
    expect(screen.getByRole('heading', { name: 'Entreprise du pilote' })).toBeInTheDocument()
  })

  it('email déjà utilisé (409) : message sous l’email, aucune étape 3', async () => {
    POST.mockResolvedValue(reponseApi(409, { detail: 'Cet email a déjà un compte Rudder' }) as never)
    rendreBackoffice('/pilotes/nouveau')
    await remplirEtape1()
    await userEvent.click(screen.getByRole('button', { name: 'Continuer' }))
    await remplirEtape2()
    await userEvent.click(screen.getByRole('button', { name: 'Créer le compte et inviter' }))
    expect(await screen.findByText('Cet email a déjà un compte Rudder')).toBeInTheDocument()
    expect(screen.getByLabelText('Email de l’artisan')).toHaveAttribute('aria-invalid', 'true')
    expect(screen.queryByText(/Compte créé/)).not.toBeInTheDocument()
  })
})
