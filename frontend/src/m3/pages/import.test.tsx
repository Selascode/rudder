import { screen, waitFor, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { reponseApi, rendreApplication } from '../../test/rendu'
import type { Prestation } from '../catalogue'
import { lireRapport } from '../importCsv'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const GET = vi.mocked(api.GET)
const POST = vi.mocked(api.POST)
const connecte = { statut: 'connecte' as const }

const prestation = (i: number): Prestation => ({
  id: `p${i}`,
  designation: `Prestation ${String(i).padStart(3, '0')}`,
  type_ligne: 'FORFAIT',
  unite: 'LOT',
  prix_unitaire_ht: '10.00',
  prix_a_confirmer: false,
  metier: null,
  alias: [],
  actif: true,
  created_at: '2026-12-03T10:00:00Z',
})

interface Options {
  params?: { query?: { decalage?: number } }
  parseAs?: string
}

/** GET simulé : /me (entreprise e1), modèle CSV, et `total` prestations servies par pages de 200. */
function simulerApi({ total = 2, modele = true }: { total?: number; modele?: boolean } = {}) {
  const toutes = Array.from({ length: total }, (_, i) => prestation(i))
  GET.mockImplementation(((chemin: string, options?: Options) => {
    if (chemin === '/me') return Promise.resolve(reponseApi(200, { utilisateur: { prenom: 'Camille' }, entreprise: { id: 'e1', profil_complet: true, decennale_expiree: false } }))
    if (chemin === '/catalogue/compteurs') return Promise.resolve(reponseApi(200, { total_actives: total, par_metier: {} }))
    if (chemin === '/prestations') {
      const debut = options?.params?.query?.decalage ?? 0
      return Promise.resolve(reponseApi(200, toutes.slice(debut, debut + 200)))
    }
    if (chemin === '/catalogue/modele-csv') {
      return Promise.resolve(modele ? { data: new Blob(['designation;type_ligne;unite;prix_unitaire_ht\r\n']), error: undefined, response: new Response() } : reponseApi(503, { detail: 'Service indisponible' }))
    }
    return Promise.resolve(reponseApi(404, { detail: 'Introuvable' }))
  }) as never)
}

/** Téléchargements interceptés : nom du fichier et contenu du Blob. */
const telechargements: Array<{ nom: string; blob: Blob }> = []
let dernierBlob: Blob | null = null

beforeEach(() => {
  GET.mockReset()
  POST.mockReset()
  localStorage.clear()
  telechargements.length = 0
  URL.createObjectURL = vi.fn((blob: Blob) => {
    dernierBlob = blob
    return 'blob:rudder'
  })
  URL.revokeObjectURL = vi.fn()
  window.scrollTo = vi.fn() // non implémenté par jsdom
  vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (this: HTMLAnchorElement) {
    if (dernierBlob) telechargements.push({ nom: this.download, blob: dernierBlob })
  })
})

afterEach(() => vi.restoreAllMocks())

const fichier = (nom = 'tarifs.csv') => new File(['designation;type_ligne;unite;prix_unitaire_ht\r\n'], nom, { type: 'text/csv' })

async function importer(nom = 'tarifs.csv') {
  await userEvent.upload(await screen.findByLabelText('Choisir un fichier Excel ou CSV'), fichier(nom))
  await userEvent.click(screen.getByRole('button', { name: 'Importer' }))
}

describe('import CSV (US-23)', () => {
  it('s’ouvre depuis E16 et exige un fichier avant d’importer', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/catalogue', connecte)
    await userEvent.click(await screen.findByRole('link', { name: 'Importer un fichier Excel / CSV' }))
    expect(routeur.state.location.pathname).toBe('/catalogue/import')
    expect(await screen.findByRole('heading', { name: 'Importer des tarifs' })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'Importer' })).toBeDisabled()
    expect(screen.getByText('Main-d’œuvre, Fourniture, Forfait')).toBeInTheDocument()
  })

  it('envoie le fichier en multipart, affiche les compteurs et les lignes refusées, puis télécharge le rapport', async () => {
    simulerApi()
    POST.mockResolvedValue(
      reponseApi(200, { nb_importees: 3, nb_mises_a_jour: 1, erreurs: [{ numero_ligne: 4, motif_rejet: 'Unité inconnue « litre »' }] }) as never,
    )
    rendreApplication('/catalogue/import', connecte)
    await importer()

    expect(await screen.findByText(/3 prestations ajoutées, 1 mise à jour, 1 ligne refusée/)).toBeInTheDocument()
    expect(window.scrollTo).toHaveBeenCalledWith({ top: 0 }) // résultat affiché en haut de l'écran
    const chemin: unknown = POST.mock.calls[0]?.[0]
    const options: unknown = POST.mock.calls[0]?.[1]
    expect(chemin).toBe('/catalogue/import-csv')
    const serialiser = typeof options === 'object' && options !== null && 'bodySerializer' in options ? options.bodySerializer : null
    const corps: unknown = typeof serialiser === 'function' ? serialiser() : null
    expect(corps).toBeInstanceOf(FormData)
    const envoye = corps instanceof FormData ? corps.get('fichier') : null
    expect(envoye instanceof File && envoye.name).toBe('tarifs.csv')

    const refusees = screen.getByRole('list', { name: 'Lignes refusées' })
    expect(within(refusees).getByRole('listitem')).toHaveTextContent('Ligne 4 : Unité inconnue « litre »')
    await userEvent.click(screen.getByRole('button', { name: 'Télécharger le rapport' }))
    expect(telechargements.map((t) => t.nom)).toEqual(['tarifs-erreurs.csv'])
    expect(await telechargements[0]?.blob.text()).toContain('4;Unité inconnue « litre »')

    // Rapport gardé sur l'appareil pour l'entreprise e1 ; le champ fichier est vidé.
    expect(lireRapport('e1')).toMatchObject({ fichier: 'tarifs.csv', nb_importees: 3, nb_mises_a_jour: 1 })
    expect(screen.getByRole('button', { name: 'Importer' })).toBeDisabled()
  })

  it('rend le « Rapport d’erreurs » de E16 actif après un import avec erreurs', async () => {
    simulerApi()
    rendreApplication('/catalogue', connecte)
    expect(await screen.findByText(/Rapport d’erreurs/)).toHaveAttribute('aria-disabled', 'true')
    expect(screen.getByText('(aucun import sur cet appareil)', { exact: false })).toBeInTheDocument()

    localStorage.setItem(
      'rudder.import-catalogue.e1',
      JSON.stringify({ fichier: 'tarifs.csv', date: '2026-12-03T09:00:00Z', nb_importees: 1, nb_mises_a_jour: 0, erreurs: [{ numero_ligne: 2, motif_rejet: 'Désignation vide' }] }),
    )
    rendreApplication('/catalogue', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Rapport d’erreurs' }))
    expect(telechargements.map((t) => t.nom)).toEqual(['tarifs-erreurs.csv'])
  })

  it('n’active pas le rapport quand le dernier import n’avait aucune erreur', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(200, { nb_importees: 2, nb_mises_a_jour: 0, erreurs: [] }) as never)
    rendreApplication('/catalogue/import', connecte)
    await importer()
    expect(await screen.findByText(/2 prestations ajoutées, 0 mise à jour\. Aucune ligne refusée\./)).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: /Rapport d’erreurs/ })).not.toBeInTheDocument()
    expect(screen.getByText('(aucune ligne refusée au dernier import)', { exact: false })).toBeInTheDocument()
  })

  it('accepte les classeurs Excel et nomme leur rapport en .csv', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(200, { nb_importees: 0, nb_mises_a_jour: 0, erreurs: [{ numero_ligne: 2, motif_rejet: 'Désignation vide' }] }) as never)
    rendreApplication('/catalogue/import', connecte)
    expect(await screen.findByLabelText('Choisir un fichier Excel ou CSV')).toHaveAttribute('accept', expect.stringContaining('.xlsx'))
    await importer('tarifs.xlsx')
    await userEvent.click(await screen.findByRole('button', { name: 'Télécharger le rapport' }))
    expect(telechargements.map((t) => t.nom)).toEqual(['tarifs-erreurs.csv'])
  })

  it('affiche le motif d’un fichier refusé en entier, sans rien garder', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(422, { detail: 'Ancien format Excel (.xls) : enregistrez le fichier en .xlsx ou en CSV.' }) as never)
    rendreApplication('/catalogue/import', connecte)
    await importer('tarifs.xls')
    expect(await screen.findByRole('alert')).toHaveTextContent('Ancien format Excel (.xls)')
    expect(lireRapport('e1')).toBeNull()
  })

  it('télécharge le modèle, ou signale l’échec', async () => {
    simulerApi()
    rendreApplication('/catalogue/import', connecte)
    await userEvent.click(await screen.findByRole('button', { name: 'Modèle' }))
    await waitFor(() => expect(telechargements.map((t) => t.nom)).toEqual(['modele-catalogue-rudder.csv']))
    expect(GET).toHaveBeenCalledWith('/catalogue/modele-csv', { parseAs: 'blob' })

    simulerApi({ modele: false })
    await userEvent.click(screen.getByRole('button', { name: 'Modèle' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('Service indisponible')
  })
})

describe('E17 — pagination au-delà de 200', () => {
  it('charge la page suivante avec « Afficher plus » et met le compteur à jour', async () => {
    simulerApi({ total: 205 })
    rendreApplication('/catalogue/prestations', connecte)
    const liste = await screen.findByRole('list', { name: 'Prestations' })
    expect(within(liste).getAllByRole('link')).toHaveLength(200)
    expect(screen.getByText('200 prestations actives ou plus')).toBeInTheDocument()

    await userEvent.click(screen.getByRole('button', { name: 'Afficher plus' }))
    await waitFor(() => expect(within(liste).getAllByRole('link')).toHaveLength(205))
    expect(GET).toHaveBeenCalledWith('/prestations', { params: { query: { q: undefined, actif: true, decalage: 200 } } })
    expect(screen.getByText('205 prestations actives')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'Afficher plus' })).not.toBeInTheDocument()
  })
})

describe('import PDF (US-28)', () => {
  const fichierPdf = (nom = 'tarifs-2026.pdf') => new File(['%PDF-1.4\n'], nom, { type: 'application/pdf' })

  it('s’ouvre depuis E16, analyse sans enregistrer, laisse corriger puis importe la sélection', async () => {
    simulerApi()
    POST.mockImplementation(((chemin: string) => {
      if (chemin === '/catalogue/import-pdf/analyser') {
        return Promise.resolve(
          reponseApi(200, {
            nb_pages: 2,
            lignes: [
              {
                designation: 'Pose de carrelage',
                type_ligne: 'MAIN_OEUVRE',
                unite: 'M2',
                prix_unitaire_ht: '48.50',
                metier: null,
                confiance: 'HAUTE',
                ligne_source: 'Pose de carrelage | m² | 48,50 €',
              },
              {
                designation: 'Pose de plinthes',
                type_ligne: 'MAIN_OEUVRE',
                unite: 'ML',
                prix_unitaire_ht: null,
                metier: null,
                confiance: 'A_VERIFIER',
                ligne_source: 'Pose de plinthes | ml | Sur devis',
              },
            ],
            avertissements: ['1 prestation sans prix détecté (laissée « à renseigner », aucun prix inventé).'],
          }),
        )
      }
      if (chemin === '/catalogue/import-pdf/valider') {
        return Promise.resolve(reponseApi(200, { nb_importees: 1, nb_mises_a_jour: 0, erreurs: [] }))
      }
      return Promise.resolve(reponseApi(404, { detail: 'Introuvable' }))
    }) as never)

    const { routeur } = rendreApplication('/catalogue', connecte)
    await userEvent.click(await screen.findByRole('link', { name: /Importer un PDF de tarifs/ }))
    expect(routeur.state.location.pathname).toBe('/catalogue/import-pdf')
    expect(screen.getByRole('button', { name: 'Analyser le PDF' })).toBeDisabled()

    await userEvent.upload(screen.getByLabelText('Choisir un fichier PDF'), fichierPdf())
    await userEvent.click(screen.getByRole('button', { name: 'Analyser le PDF' }))

    const liste = await screen.findByRole('list', { name: 'Prestations détectées dans le PDF' })
    const items = within(liste).getAllByRole('listitem')
    expect(items).toHaveLength(2)
    expect(within(items[0]!).getByText('Lu')).toBeInTheDocument()
    expect(within(items[1]!).getByText('À vérifier')).toBeInTheDocument()

    // L'artisan ajuste le tarif de la 1re ligne, décoche la 2e et choisit le métier Carrelage.
    const champPrix = within(items[0]!).getByLabelText('Prix unitaire HT (€)')
    await userEvent.clear(champPrix)
    await userEvent.type(champPrix, '49,50')
    await userEvent.click(within(items[1]!).getByRole('checkbox', { name: 'Inclure Pose de plinthes' }))
    await userEvent.selectOptions(screen.getByLabelText('Métier à associer (facultatif)'), 'CARRELAGE')

    await userEvent.click(screen.getByRole('button', { name: 'Importer 1 prestation' }))

    expect(await screen.findByText(/1 prestation ajoutée, 0 mise à jour\./)).toBeInTheDocument()
    expect(POST).toHaveBeenLastCalledWith('/catalogue/import-pdf/valider', {
      body: {
        prestations: [
          {
            designation: 'Pose de carrelage',
            type_ligne: 'MAIN_OEUVRE',
            unite: 'M2',
            prix_unitaire_ht: '49.50',
            metier: 'CARRELAGE',
          },
        ],
      },
    })
  })

  it('affiche l’erreur d’un PDF scanné ou illisible', async () => {
    simulerApi()
    POST.mockResolvedValue(reponseApi(422, { detail: 'Ce PDF ne contient pas de texte lisible (document scanné ?).' }) as never)
    rendreApplication('/catalogue/import-pdf', connecte)
    await userEvent.upload(await screen.findByLabelText('Choisir un fichier PDF'), fichierPdf('scan.pdf'))
    await userEvent.click(screen.getByRole('button', { name: 'Analyser le PDF' }))
    expect(await screen.findByRole('alert')).toHaveTextContent('document scanné')
  })
})
