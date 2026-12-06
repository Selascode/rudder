import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { reponseApi, rendreApplication } from '../../test/rendu'
import type { CatalogueMetierResume, Prestation } from '../catalogue'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const PATCH = vi.mocked(api.PATCH)
const connecte = { statut: 'connecte' as const }

const prestation = (surcharges: Partial<Prestation> = {}): Prestation => ({
  id: 'p1',
  designation: 'Pose de carrelage',
  type_ligne: 'MAIN_OEUVRE',
  unite: 'M2',
  prix_unitaire_ht: '1900.50',
  prix_a_confirmer: false,
  metier: 'CARRELAGE',
  alias: ['faïence', 'carreaux'],
  actif: true,
  created_at: '2026-12-02T10:00:00Z',
  ...surcharges,
})
const forfait = prestation({
  id: 'p2',
  designation: 'Forfait déplacement',
  type_ligne: 'FORFAIT',
  unite: 'FORFAIT',
  prix_unitaire_ht: null,
  prix_a_confirmer: true,
  metier: null,
  alias: [],
})
const ancienne = prestation({ id: 'p3', designation: 'Ancienne pose', actif: false, metier: null, alias: [] })

const METIERS_API: CatalogueMetierResume[] = [
  {
    code: 'PLOMBERIE',
    libelle: 'Plomberie / Chauffage',
    description: 'Sanitaires, chauffe-eau, robinetterie',
    nb_prestations: 10,
    exemples: ['Main-d’œuvre plomberie', 'Remplacement de chauffe-eau électrique', 'Pose de mitigeur'],
  },
  {
    code: 'CARRELAGE',
    libelle: 'Carrelage / Faïence',
    description: 'Ragréage, pose de carrelage, faïence',
    nb_prestations: 9,
    exemples: ['Ragréage', 'Pose de carrelage', 'Pose de faïence'],
  },
]

interface Options {
  params?: { path?: Record<string, string>; query?: { q?: string; inclure_inactives?: boolean; actif?: boolean; metier?: string; decalage?: number } }
}

/** GET simulé : la liste dépend de `actif`, `inclure_inactives` et `metier` (une seule page), la fiche de l'identifiant. */
function simulerApi(liste: Prestation[] = [prestation(), forfait], toutes: Prestation[] = [...liste, ancienne]) {
  GET.mockImplementation(((chemin: string, options?: Options) => {
    if (chemin === '/me') return Promise.resolve(reponseApi(200, { utilisateur: { prenom: 'Camille' }, entreprise: { profil_complet: true, decennale_expiree: false } }))
    if (chemin === '/catalogue/compteurs') {
      const par_metier: Record<string, number> = {}
      for (const p of liste) if (p.metier) par_metier[p.metier] = (par_metier[p.metier] ?? 0) + 1
      return Promise.resolve(reponseApi(200, { total_actives: liste.length, par_metier }))
    }
    if (chemin === '/catalogue/metiers') return Promise.resolve(reponseApi(200, METIERS_API))
    if (chemin === '/prestations') {
      const query = options?.params?.query
      if (query?.decalage) return Promise.resolve(reponseApi(200, []))
      let resultat = query?.actif === false ? toutes.filter((p) => !p.actif) : query?.inclure_inactives ? toutes : liste
      if (query?.metier) resultat = resultat.filter((p) => p.metier === query.metier)
      return Promise.resolve(reponseApi(200, resultat))
    }
    if (chemin === '/prestations/{prestation_id}') {
      const trouvee = toutes.find((p) => p.id === options?.params?.path?.prestation_id)
      return Promise.resolve(trouvee ? reponseApi(200, trouvee) : reponseApi(404, { detail: 'Prestation introuvable' }))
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
  it('mène de l’accueil au catalogue (E16), puis à la liste (E17) et à une fiche', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/accueil', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Menu' }))
    await userEvent.click(screen.getByRole('link', { name: /Catalogue de prix/ }))
    expect(routeur.state.location.pathname).toBe('/catalogue')
    expect(await screen.findByRole('heading', { name: 'Catalogue de prix' })).toBeInTheDocument()

    await userEvent.click(screen.getByRole('link', { name: 'Tout voir' }))
    expect(routeur.state.location.pathname).toBe('/catalogue/prestations')
    await userEvent.click(await screen.findByRole('link', { name: /Pose de carrelage/ }))
    expect(routeur.state.location.pathname).toBe('/catalogue/prestations/p1')
    expect(await screen.findByDisplayValue('Pose de carrelage')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('link', { name: 'Retour' }))
    expect(routeur.state.location.pathname).toBe('/catalogue/prestations')
  })

  it('transmet la recherche de E16 à la liste', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/catalogue', connecte)
    await userEvent.type(await screen.findByRole('searchbox', { name: 'Rechercher une prestation' }), 'carrelage{Enter}')
    expect(routeur.state.location.pathname).toBe('/catalogue/prestations')
    expect(routeur.state.location.search).toBe('?q=carrelage')
    expect(await screen.findByRole('searchbox', { name: 'Rechercher une prestation' })).toHaveValue('carrelage')
  })
})

describe('E16 — Catalogue de prix', () => {
  it('compte les prestations réelles, regroupe par métier, ouvre le catalogue type et grise l’import PDF', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(200, { metier: 'PLOMBERIE', libelle: 'Plomberie / Chauffage', nb_ajoutees: 10, nb_deja_presentes: 0 }) as never)
    rendreApplication('/catalogue', connecte)
    expect(await screen.findByText('2 prestations actives')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Importer un fichier Excel / CSV' })).toHaveAttribute('href', '/catalogue/import')
    expect(screen.getByRole('group', { name: 'Importer un PDF de tarifs : Bientôt disponible' })).toHaveAttribute('aria-disabled', 'true')

    // Regroupement réel par métier (Carrelage : 1 prestation active).
    const parMetier = screen.getByRole('list', { name: 'Prestations par métier' })
    expect(within(parMetier).getByRole('link', { name: /Carrelage \/ Faïence.*1 prestation/ })).toHaveAttribute('href', '/catalogue/prestations?metier=CARRELAGE')

    // Ouverture et chargement d'un catalogue type par métier (US-26).
    await userEvent.click(screen.getByRole('button', { name: /Catalogue type par métier/ }))
    const listeMetiers = await screen.findByRole('list', { name: 'Catalogues types par métier' })
    const plomb = within(listeMetiers).getByText('Plomberie / Chauffage').closest('li')!
    await userEvent.click(within(plomb).getByRole('button', { name: 'Charger' }))
    expect(POST).toHaveBeenCalledWith('/catalogue/metiers/{code}', { params: { path: { code: 'PLOMBERIE' } } })
    expect(await screen.findByText(/10 prestations ajoutées \(Plomberie \/ Chauffage\)/)).toBeInTheDocument()
  })

  it('affiche un état de chargement puis une erreur avec « Réessayer »', async () => {
    GET.mockResolvedValueOnce(reponseApi(503, { detail: 'Service indisponible' }) as never)
    rendreApplication('/catalogue', connecte)
    expect(screen.getByRole('status')).toHaveTextContent('Chargement du catalogue…')
    expect(await screen.findByRole('alert')).toHaveTextContent('Service indisponible')
    simulerApi()
    await userEvent.click(screen.getByRole('button', { name: 'Réessayer' }))
    expect(await screen.findByText('2 prestations actives')).toBeInTheDocument()
  })
})

describe('E17 — Mes prestations', () => {
  it('affiche le prix, le métier, les alias vocaux et filtre par métier', async () => {
    simulerApi()
    rendreApplication('/catalogue/prestations', connecte)
    const liste = await screen.findByRole('list', { name: 'Prestations' })
    const carrelage = within(liste).getByRole('link', { name: /Pose de carrelage/ })
    // Espaces insécables conservées (toHaveTextContent les normaliserait).
    expect(carrelage.textContent).toContain('1\u00a0900,50\u00a0€')
    expect(carrelage).toHaveTextContent('HT / m²')
    expect(carrelage).toHaveTextContent('Main-d’œuvre')
    expect(carrelage).toHaveTextContent('Carrelage / Faïence')
    expect(carrelage).toHaveTextContent('faïence · carreaux')
    const sansPrix = within(liste).getByRole('link', { name: /Forfait déplacement/ })
    expect(sansPrix).toHaveTextContent('À renseigner')
    expect(sansPrix).toHaveTextContent('HT / forfait')

    // Filtre par métier (US-26).
    const filtresMetier = screen.getByRole('group', { name: 'Filtrer par métier' })
    await userEvent.click(within(filtresMetier).getByRole('button', { name: 'Carrelage / Faïence' }))
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/prestations', { params: { query: { q: undefined, actif: true, metier: 'CARRELAGE', decalage: 0 } } }))
  })

  it('cherche côté serveur après la saisie', async () => {
    simulerApi()
    rendreApplication('/catalogue/prestations', connecte)
    await userEvent.type(await screen.findByRole('searchbox', { name: 'Rechercher une prestation' }), 'pose')
    await waitFor(() => expect(GET).toHaveBeenCalledWith('/prestations', { params: { query: { q: 'pose', actif: true, metier: undefined, decalage: 0 } } }))
  })

  it('liste les prestations désactivées pour pouvoir les réactiver', async () => {
    simulerApi()
    rendreApplication('/catalogue/prestations', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Désactivées' }))
    const liste = await screen.findByRole('list', { name: 'Prestations' })
    await waitFor(() => expect(within(liste).getAllByRole('link')).toHaveLength(1))
    expect(within(liste).getByRole('link', { name: /Ancienne pose/ })).toHaveTextContent('Désactivée')
  })

  it('propose de créer la première prestation quand le catalogue est vide', async () => {
    simulerApi([], [])
    rendreApplication('/catalogue/prestations', connecte)
    expect(await screen.findByText(/Aucune prestation : ajoutez la première/)).toBeInTheDocument()
    expect(screen.getByRole('link', { name: 'Nouvelle' })).toHaveAttribute('href', '/catalogue/prestations/nouvelle')
  })
})

describe('Fiche prestation', () => {
  async function remplir(prix: string) {
    await userEvent.type(await screen.findByLabelText('Désignation'), 'Isolation des combles')
    await userEvent.click(screen.getByRole('radio', { name: 'Fourniture' }))
    await userEvent.selectOptions(screen.getByLabelText('Unité'), 'Mètre carré (m²)')
    if (prix) await userEvent.type(screen.getByLabelText('Prix unitaire HT (€, facultatif)'), prix)
  }

  it('refuse un prix invalide sans appeler l’API', async () => {
    simulerApi()
    rendreApplication('/catalogue/prestations/nouvelle', connecte)
    await remplir('-12')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByText(/Prix invalide/)).toBeInTheDocument()
    expect(POST).not.toHaveBeenCalled()
  })

  it('crée la prestation avec prix, métier et alias vocaux, puis revient à la liste', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(201, prestation({ id: 'p9' })) as never)
    const { routeur } = rendreApplication('/catalogue/prestations/nouvelle', connecte)
    await remplir('32,5')
    await userEvent.selectOptions(screen.getByLabelText('Métier (facultatif)'), 'PLATRERIE')
    await userEvent.type(screen.getByLabelText('Ajouter un alias vocal'), 'laine soufflée, combles')
    await userEvent.click(screen.getByRole('button', { name: 'Ajouter' }))
    expect(within(screen.getByRole('list', { name: 'Alias enregistrés' })).getByText('laine soufflée')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(routeur.state.location.pathname).toBe('/catalogue/prestations'))
    expect(POST).toHaveBeenCalledWith('/prestations', {
      body: {
        designation: 'Isolation des combles',
        type_ligne: 'FOURNITURE',
        unite: 'M2',
        prix_unitaire_ht: '32.5',
        metier: 'PLATRERIE',
        alias: ['laine soufflée', 'combles'],
      },
    })
  })

  it('crée une prestation sans prix : null, jamais 0', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(201, forfait) as never)
    rendreApplication('/catalogue/prestations/nouvelle', connecte)
    await remplir('')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    await waitFor(() => expect(POST).toHaveBeenCalledWith('/prestations', { body: expect.objectContaining({ prix_unitaire_ht: null }) }))
  })

  it('affiche le doublon (409) sous la désignation ou sous les alias vocaux', async () => {
    simulerApi()
    POST.mockResolvedValueOnce(reponseApi(409, { detail: 'Une prestation active porte déjà cette désignation' }) as never)
    rendreApplication('/catalogue/prestations/nouvelle', connecte)
    await remplir('10')
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByText('Une prestation active porte déjà cette désignation')).toBeInTheDocument()
    expect(screen.getByLabelText('Désignation')).toHaveAttribute('aria-invalid', 'true')

    POST.mockResolvedValueOnce(reponseApi(409, { detail: 'Un de ces alias vocaux est déjà utilisé par une autre prestation' }) as never)
    await userEvent.click(screen.getByRole('button', { name: 'Enregistrer' }))
    expect(await screen.findByText('Un de ces alias vocaux est déjà utilisé par une autre prestation')).toBeInTheDocument()
  })

  it('reprend le prix, le métier et les alias pour l’édition, puis désactive la prestation', async () => {
    simulerApi()
    PATCH.mockResolvedValue(reponseApi(200, prestation({ actif: false })) as never)
    rendreApplication('/catalogue/prestations/p1', connecte)
    expect(await screen.findByLabelText('Prix unitaire HT (€, facultatif)')).toHaveValue('1900,50')
    expect(screen.getByLabelText('Métier (facultatif)')).toHaveValue('CARRELAGE')
    expect(screen.getByRole('radio', { name: 'Main-d’œuvre' })).toHaveAttribute('aria-checked', 'true')
    expect(within(screen.getByRole('list', { name: 'Alias enregistrés' })).getByText('faïence')).toBeInTheDocument()
    await userEvent.click(screen.getByRole('button', { name: 'Désactiver la prestation' }))
    expect(PATCH).toHaveBeenCalledWith('/prestations/{prestation_id}', { params: { path: { prestation_id: 'p1' } }, body: { actif: false } })
    expect(await screen.findByRole('button', { name: 'Réactiver la prestation' })).toBeInTheDocument()
  })

  it('signale une prestation introuvable (autre entreprise ou supprimée de l’URL)', async () => {
    simulerApi()
    rendreApplication('/catalogue/prestations/inconnue', connecte)
    expect(await screen.findByRole('alert')).toHaveTextContent('Prestation introuvable')
  })
})
