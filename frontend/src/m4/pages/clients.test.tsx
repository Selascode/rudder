import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { reponseApi, rendreApplication } from '../../test/rendu'
import type { Client, FicheClient } from '../clients'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const PATCH = vi.mocked(api.PATCH)
const connecte = { statut: 'connecte' as const }

const client = (surcharges: Partial<Client> = {}): Client => ({
  id: 'c1',
  nom_ou_raison_sociale: 'DUPONT Jean',
  type_client: 'PARTICULIER',
  siret: null,
  email: 'jean.dupont@example.com',
  telephone: '06 12 34 56 78',
  adresse_facturation: '12 rue des Lilas, 69003 Lyon',
  actif: true,
  created_at: '2026-11-15T10:00:00Z',
  ...surcharges,
})
const pro = client({ id: 'c2', nom_ou_raison_sociale: 'Bâti-Rhône SARL', type_client: 'PRO', siret: '73282932000074', email: null, telephone: null })
const fiche: FicheClient = {
  ...client(),
  chantiers: [{ id: 'ch1', client_id: 'c1', libelle: 'Salle de bain', adresse_chantier: '12 rue des Lilas, 69003 Lyon', notes_acces: 'Code portail 4521', actif: true, created_at: '2026-11-15T10:00:00Z' }],
}

interface Options {
  params?: { path?: Record<string, string>; query?: { q?: string; type_client?: string } }
}

function simulerApi(liste: Client[] = [pro, client()]) {
  GET.mockImplementation(((chemin: string, options?: Options) => {
    if (chemin === '/me') return Promise.resolve(reponseApi(200, { utilisateur: { prenom: 'Camille' }, entreprise: { profil_complet: true, decennale_expiree: false } }))
    if (chemin === '/clients') {
      const type = options?.params?.query?.type_client
      return Promise.resolve(reponseApi(200, type ? liste.filter((c) => c.type_client === type) : liste))
    }
    if (chemin === '/clients/{client_id}') {
      const id = options?.params?.path?.client_id
      if (id === 'c1') return Promise.resolve(reponseApi(200, fiche))
      if (id === 'c2') return Promise.resolve(reponseApi(200, { ...pro, chantiers: [] }))
      return Promise.resolve(reponseApi(404, { detail: 'Client introuvable' }))
    }
    return Promise.resolve(reponseApi(404, { detail: 'Introuvable' }))
  }) as never)
}

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
  PATCH.mockReset()
})

describe('navigation', () => {
  it('mène de l’accueil à la liste (E18), à la fiche (E19), puis à la modification d’un chantier', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('link', { name: /Clients/ }))
    expect(routeur.state.location.pathname).toBe('/clients')
    await userEvent.click(await screen.findByRole('link', { name: /DUPONT Jean/ }))
    expect(routeur.state.location.pathname).toBe('/clients/c1')
    expect(await screen.findByRole('heading', { name: 'DUPONT Jean' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: /Salle de bain/ }))
    expect(routeur.state.location.pathname).toBe('/clients/c1/chantiers/ch1')
    expect(await screen.findByDisplayValue('Code portail 4521')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('link', { name: 'Annuler' }))
    expect(routeur.state.location.pathname).toBe('/clients/c1')
  })
})

describe('E18 — Clients', () => {
  it('regroupe par lettre, filtre par type et grise « Devis en cours » sans statut inventé', async () => {
    simulerApi()
    rendreApplication('/clients', connecte)
    expect(await screen.findByText('2 clients')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Clients B' })).getByRole('link')).toHaveTextContent('Bâti-Rhône SARL')
    expect(within(screen.getByRole('list', { name: 'Clients D' })).getByRole('link')).toHaveTextContent('Particulier')
    expect(screen.getByRole('group', { name: 'Devis en cours : Bientôt disponible' })).toHaveAttribute('aria-disabled', 'true')
    expect(screen.queryByText(/Envoyé|Accepté|Brouillon/)).not.toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Professionnels' }))
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/clients', { params: { query: { q: undefined, type_client: 'PRO' } } }))
    expect(await screen.findByText('1 client')).toBeInTheDocument()
  })

  it('cherche par nom côté serveur', async () => {
    simulerApi()
    rendreApplication('/clients', connecte)
    await userEvent.type(await screen.findByRole('searchbox', { name: 'Rechercher un client' }), 'dup')
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/clients', { params: { query: { q: 'dup', type_client: undefined } } }))
  })

  it('affiche le chargement puis l’erreur avec « Réessayer »', async () => {
    GET.mockResolvedValueOnce(reponseApi(500, {}) as never)
    rendreApplication('/clients', connecte)
    expect(screen.getByRole('status')).toHaveTextContent('Chargement de vos clients…')
    expect(await screen.findByRole('alert')).toHaveTextContent('Impossible de charger vos clients.')
    simulerApi()
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByText('2 clients')).toBeInTheDocument()
  })
})

describe('E10 bis 1a — Nouvelle fiche client', () => {
  it('crée le client et son chantier à la même adresse, puis ouvre la fiche', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(201, fiche) as never)
    const { routeur } = rendreApplication('/clients/nouveau', connecte)
    const nom = await screen.findByLabelText('Nom et prénom')
    expect(nom).toHaveAttribute('placeholder', 'DUPONT Jean')
    await userEvent.type(nom, 'DUPONT Jean')
    await userEvent.type(screen.getByLabelText('Téléphone'), '06 12 34 56 78')
    await userEvent.type(screen.getByLabelText('Adresse'), '12 rue des Lilas, 69003 Lyon')
    expect(screen.getByLabelText('Le chantier est à cette adresse')).toBeChecked()
    expect(screen.getByRole('group', { name: 'Photos du chantier : Bientôt disponible' })).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Créer la fiche' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/clients/c1'))
    expect(POST).toHaveBeenCalledWith('/clients', {
      body: {
        type_client: 'PARTICULIER',
        nom_ou_raison_sociale: 'DUPONT Jean',
        siret: null,
        email: null,
        telephone: '06 12 34 56 78',
        adresse_facturation: '12 rue des Lilas, 69003 Lyon',
        chantier: { libelle: 'Adresse du client', adresse_chantier: '12 rue des Lilas, 69003 Lyon' },
      },
    })
  })

  it('professionnel : « Raison sociale » et SIRET contrôlé avant tout appel', async () => {
    simulerApi()
    rendreApplication('/clients/nouveau', connecte)
    await userEvent.click(await screen.findByRole('radio', { name: 'Professionnel' }))
    await userEvent.type(screen.getByLabelText('Raison sociale'), 'Bâti-Rhône SARL')
    await userEvent.type(screen.getByLabelText('SIRET (facultatif)'), '732 829 320 00075')
    await userEvent.click(screen.getByRole('button', { name: 'Créer la fiche' }))
    expect(await screen.findByText(/SIRET invalide/)).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('chantier ailleurs : demande le nom et l’adresse ensemble', async () => {
    simulerApi()
    rendreApplication('/clients/nouveau', connecte)
    await userEvent.type(await screen.findByLabelText('Nom et prénom'), 'DUPONT Jean')
    await userEvent.click(screen.getByLabelText('Le chantier est à cette adresse'))
    await userEvent.type(screen.getByLabelText('Nom du chantier'), 'Cuisine')
    await userEvent.click(screen.getByRole('button', { name: 'Créer la fiche' }))
    expect(await screen.findByText('Saisissez l’adresse du chantier.')).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('affiche une erreur 422 de l’API sous le champ concerné', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(422, { detail: [{ loc: ['body', 'email'], msg: 'value is not a valid email address' }] }) as never)
    rendreApplication('/clients/nouveau', connecte)
    await userEvent.type(await screen.findByLabelText('Nom et prénom'), 'DUPONT Jean')
    await userEvent.type(screen.getByLabelText('E-mail'), 'jean@exemple.fr')
    await userEvent.click(screen.getByRole('button', { name: 'Créer la fiche' }))
    expect(await screen.findByText('value is not a valid email address')).toBeInTheDocument()
    expect(screen.getByLabelText('E-mail')).toHaveAttribute('aria-invalid', 'true')
  })
})

describe('E19 — Fiche client', () => {
  it('montre coordonnées et chantiers réels ; itinéraire, photos, historique et devis en « Bientôt »', async () => {
    simulerApi()
    rendreApplication('/clients/c1', connecte)
    expect(await screen.findByText('Particulier · client depuis nov. 2026')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Appeler' })).toHaveAttribute('href', 'tel:0612345678')
    expect(screen.getByRole('link', { name: 'E-mail' })).toHaveAttribute('href', 'mailto:jean.dupont@example.com')
    for (const nom of ['Itinéraire', 'Photos et notes de chantier', 'Devis, factures et historique du client', 'Nouveau devis pour ce client']) {
      expect(screen.getByRole('group', { name: `${nom} : Bientôt disponible` })).toHaveAttribute('aria-disabled', 'true')
    }
    expect(within(screen.getByRole('list', { name: 'Chantiers' })).getByRole('link')).toHaveTextContent('Code portail 4521')
  })

  it('n’offre pas d’appel sans téléphone (tuile inactive, pas de faux lien)', async () => {
    simulerApi()
    rendreApplication('/clients/c2', connecte)
    expect(await screen.findByRole('heading', { name: 'Bâti-Rhône SARL' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Appeler/ })).not.toBeInTheDocument()
    expect(screen.getByText('SIRET')).toBeInTheDocument()
    expect(screen.getByText('Aucun chantier : ajoutez l’adresse des travaux.')).toBeInTheDocument()
  })

  it('signale un client introuvable (autre entreprise)', async () => {
    simulerApi()
    rendreApplication('/clients/inconnu', connecte)
    expect(await screen.findByRole('alert')).toHaveTextContent('Client introuvable')
  })

  it('modifie les coordonnées : champ vidé envoyé à null', async () => {
    simulerApi()
    PATCH.mockResolvedValue(reponseApi(200, fiche) as never)
    const { routeur } = rendreApplication('/clients/c1/modifier', connecte)
    await userEvent.clear(await screen.findByLabelText('E-mail'))
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/clients/c1'))
    expect(PATCH).toHaveBeenCalledWith('/clients/{client_id}', { params: { path: { client_id: 'c1' } }, body: expect.objectContaining({ email: null, telephone: '06 12 34 56 78' }) })
  })

  it('ajoute un chantier au client', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(201, fiche.chantiers[0]) as never)
    const { routeur } = rendreApplication('/clients/c1/chantiers/nouveau', connecte)
    await userEvent.type(await screen.findByLabelText('Nom du chantier'), 'Cuisine')
    await userEvent.type(screen.getByLabelText('Adresse du chantier'), '3 place Bellecour, 69002 Lyon')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/clients/c1'))
    expect(POST).toHaveBeenCalledWith('/clients/{client_id}/chantiers', {
      params: { path: { client_id: 'c1' } },
      body: { libelle: 'Cuisine', adresse_chantier: '3 place Bellecour, 69002 Lyon', notes_acces: null },
    })
  })
})
