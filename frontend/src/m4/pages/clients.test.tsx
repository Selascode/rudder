import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { reponseApi, rendreApplication } from '../../test/rendu'
import type { Client, FicheClient } from '../clients'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn(), DELETE: vi.fn() } }))
const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const PATCH = vi.mocked(api.PATCH)
const DELETE = vi.mocked(api.DELETE)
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
  nb_devis_en_cours: 1,
  created_at: '2026-11-15T10:00:00Z',
  ...surcharges,
})
const pro = client({ id: 'c2', nom_ou_raison_sociale: 'Bâti-Rhône SARL', type_client: 'PRO', siret: '73282932000074', email: null, telephone: null, nb_devis_en_cours: 0 })
const fiche: FicheClient = {
  ...client(),
  chantiers: [{ id: 'ch1', client_id: 'c1', libelle: 'Salle de bain', adresse_chantier: '12 rue des Lilas, 69003 Lyon', notes_acces: 'Code portail 4521', actif: true, created_at: '2026-11-15T10:00:00Z' }],
  devis: [
    {
      id: 'd1',
      numero: 'D-2026-004',
      numero_version: 1,
      statut: 'ENVOYE',
      objet: 'Rénovation salle de bain',
      total_ttc: '2450.00',
      date_emission: '2026-11-20',
      created_at: '2026-11-20T09:00:00Z',
    },
  ],
  pieces: [
    {
      id: 'note1',
      type_element: 'NOTE',
      client_id: null,
      chantier_id: 'ch1',
      chantier_libelle: 'Salle de bain',
      texte_note: 'Clé chez la gardienne',
      taille_octets: null,
      created_at: '2026-11-16T08:00:00Z',
    },
  ],
}

interface Options {
  params?: { path?: Record<string, string>; query?: { q?: string; type_client?: string; avec_devis_en_cours?: boolean; decalage?: number } }
}

function simulerApi(liste: Client[] = [pro, client()]) {
  GET.mockImplementation(((chemin: string, options?: Options) => {
    if (chemin === '/me') return Promise.resolve(reponseApi(200, { utilisateur: { prenom: 'Camille' }, entreprise: { profil_complet: true, decennale_expiree: false } }))
    if (chemin === '/clients') {
      const query = options?.params?.query
      if (query?.decalage) return Promise.resolve(reponseApi(200, []))
      let res = liste
      if (query?.type_client) res = res.filter((c) => c.type_client === query.type_client)
      if (query?.avec_devis_en_cours) res = res.filter((c) => c.nb_devis_en_cours > 0)
      return Promise.resolve(reponseApi(200, res))
    }
    if (chemin === '/clients/{client_id}') {
      const id = options?.params?.path?.client_id
      if (id === 'c1') return Promise.resolve(reponseApi(200, fiche))
      if (id === 'c2') return Promise.resolve(reponseApi(200, { ...pro, chantiers: [], devis: [], pieces: [] }))
      return Promise.resolve(reponseApi(404, { detail: 'Client introuvable' }))
    }
    return Promise.resolve(reponseApi(404, { detail: 'Introuvable' }))
  }) as never)
}

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
  PATCH.mockReset()
  DELETE.mockReset()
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
  it('regroupe par lettre, affiche les devis en cours et filtre par type ou devis en cours', async () => {
    simulerApi()
    rendreApplication('/clients', connecte)
    expect(await screen.findByText('2 clients')).toBeInTheDocument()
    expect(within(screen.getByRole('list', { name: 'Clients B' })).getByRole('link')).toHaveTextContent('Bâti-Rhône SARL')
    expect(within(screen.getByRole('list', { name: 'Clients D' })).getByRole('link')).toHaveTextContent('1 devis en cours')

    await userEvent.click(screen.getByRole('button', { name: 'Devis en cours' }))
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/clients', { params: { query: { q: undefined, type_client: undefined, avec_devis_en_cours: true, decalage: 0 } } }))
    expect(await screen.findByText('1 client')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Devis en cours' }))
    await userEvent.click(screen.getByRole('button', { name: 'Professionnels' }))
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/clients', { params: { query: { q: undefined, type_client: 'PRO', avec_devis_en_cours: undefined, decalage: 0 } } }))
  })

  it('cherche par nom côté serveur', async () => {
    simulerApi()
    rendreApplication('/clients', connecte)
    await userEvent.type(await screen.findByRole('searchbox', { name: 'Rechercher un client' }), 'dup')
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/clients', { params: { query: { q: 'dup', type_client: undefined, avec_devis_en_cours: undefined, decalage: 0 } } }))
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
  it('crée le client, son chantier et téléverse une photo de chantier, puis ouvre la fiche', async () => {
    simulerApi()
    POST.mockResolvedValueOnce(reponseApi(201, fiche) as never)
    POST.mockResolvedValueOnce(reponseApi(201, { id: 'ph1', type_element: 'PHOTO', client_id: null, chantier_id: 'ch1', chantier_libelle: 'Salle de bain', texte_note: null, taille_octets: 1200, created_at: '2026-11-16T08:00:00Z' }) as never)
    const { routeur } = rendreApplication('/clients/nouveau', connecte)
    const nom = await screen.findByLabelText('Nom et prénom')
    expect(nom).toHaveAttribute('placeholder', 'DUPONT Jean')
    await userEvent.type(nom, 'DUPONT Jean')
    await userEvent.type(screen.getByLabelText('Téléphone'), '06 12 34 56 78')
    await userEvent.type(screen.getByLabelText('Adresse'), '12 rue des Lilas, 69003 Lyon')
    expect(screen.getByLabelText('Le chantier est à cette adresse')).toBeChecked()
    await userEvent.upload(screen.getByLabelText('Ajouter des photos'), new File(['png'], 'sdb.png', { type: 'image/png' }))
    expect(screen.getByText('sdb.png')).toBeInTheDocument()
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
    expect(POST).toHaveBeenCalledWith(
      '/clients/{client_id}/photos',
      expect.objectContaining({ params: { path: { client_id: 'c1' }, query: { chantier_id: 'ch1' } } }),
    )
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
  it('montre coordonnées, chantiers, devis du client, notes/photos et itinéraire multi-services', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(201, fiche.pieces[0]) as never)
    DELETE.mockResolvedValue({ data: undefined, error: undefined, response: new Response(null, { status: 204 }) } as never)
    rendreApplication('/clients/c1', connecte)
    expect(await screen.findByText('Particulier · client depuis nov. 2026')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Appeler' })).toHaveAttribute('href', 'tel:0612345678')
    expect(screen.getByRole('link', { name: 'E-mail' })).toHaveAttribute('href', 'mailto:jean.dupont@example.com')

    // Itinéraire : ouvre la fenêtre avec Google Maps, Apple Plans et Waze.
    await userEvent.click(screen.getByRole('button', { name: 'Itinéraire' }))
    const fenetre = screen.getByRole('dialog', { name: 'Itinéraire' })
    expect(within(fenetre).getByRole('link', { name: /Google Maps/ })).toHaveAttribute('href', expect.stringContaining('google.com/maps/dir'))
    expect(within(fenetre).getByRole('link', { name: /Apple Plans/ })).toHaveAttribute('href', expect.stringContaining('maps.apple.com'))
    expect(within(fenetre).getByRole('link', { name: /Waze/ })).toHaveAttribute('href', expect.stringContaining('waze.com/ul'))
    await userEvent.click(within(fenetre).getByRole('button', { name: /Fermer/ }))

    expect(within(screen.getByRole('list', { name: 'Chantiers' })).getByRole('link')).toHaveTextContent('Code portail 4521')

    // US-34 : devis du client.
    const devis = screen.getByRole('list', { name: 'Devis du client' })
    expect(within(devis).getByRole('link', { name: /D-2026-004/ })).toHaveAttribute('href', '/devis/d1')
    expect(devis).toHaveTextContent('Rénovation salle de bain')
    expect(devis).toHaveTextContent('Envoyé')

    // US-35 : notes existantes, ajout d'une note, suppression.
    expect(within(screen.getByRole('list', { name: 'Notes du dossier' })).getByText('Clé chez la gardienne')).toBeInTheDocument()
    await userEvent.type(screen.getByLabelText('Ajouter une note'), 'Prévoir une bâche')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter la note' }))
    expect(POST).toHaveBeenCalledWith('/clients/{client_id}/notes', {
      params: { path: { client_id: 'c1' } },
      body: { texte_note: 'Prévoir une bâche', chantier_id: null },
    })
    await userEvent.click(screen.getByRole('button', { name: 'Supprimer la note' }))
    expect(DELETE).toHaveBeenCalledWith('/pieces/{piece_id}', { params: { path: { piece_id: 'note1' } } })
  })

  it('n’offre pas d’appel sans téléphone (tuile inactive, pas de faux lien)', async () => {
    simulerApi()
    rendreApplication('/clients/c2', connecte)
    expect(await screen.findByRole('heading', { name: 'Bâti-Rhône SARL' })).toBeInTheDocument()
    expect(screen.queryByRole('link', { name: /Appeler/ })).not.toBeInTheDocument()
    expect(screen.getByText('SIRET')).toBeInTheDocument()
    expect(screen.getByText('Aucun chantier : ajoutez l’adresse des travaux.')).toBeInTheDocument()
    expect(screen.getByText('Aucun devis pour ce client pour l’instant.')).toBeInTheDocument()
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
