import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import { LIMITE_LISTE } from '../listes'
import type { Prestation } from './catalogue'
import { NOM_MODELE, type ResultatImport, telecharger } from './importCsv'

type Creation = components['schemas']['PrestationCreate']
type MiseAJour = components['schemas']['PrestationUpdate']

const CLE = ['prestations'] as const

/** GET /prestations : première page (200 au plus), actives par défaut (E16). */
export function usePrestations({ q = '', inclureInactives = false }: { q?: string; inclureInactives?: boolean } = {}) {
  return useQuery({
    queryKey: [...CLE, 'liste', { q, inclureInactives }],
    placeholderData: keepPreviousData, // pas d'écran vide entre deux frappes
    queryFn: async () => {
      const { data, error } = await api.GET('/prestations', { params: { query: { q: q || undefined, inclure_inactives: inclureInactives } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger le catalogue.'))
      return data
    },
  })
}

/**
 * GET /prestations page par page (E17) : 200 par page, `decalage` pour la suivante.
 * `actif` filtre exactement (actives ou désactivées), pour que chaque page soit pleine.
 */
export function usePagesPrestations({ q, actif }: { q: string; actif: boolean }) {
  return useInfiniteQuery({
    queryKey: [...CLE, 'liste', 'pages', { q, actif }],
    placeholderData: keepPreviousData,
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => {
      const { data, error } = await api.GET('/prestations', { params: { query: { q: q || undefined, actif, decalage: pageParam } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger le catalogue.'))
      return data
    },
    // Page pleine : il peut en rester (une page suivante vide se termine simplement).
    getNextPageParam: (page, pages) => (page.length === LIMITE_LISTE ? pages.length * LIMITE_LISTE : undefined),
  })
}

export function usePrestation(id: string) {
  return useQuery({
    queryKey: [...CLE, 'fiche', id],
    queryFn: async () => {
      const { data, error } = await api.GET('/prestations/{prestation_id}', { params: { path: { prestation_id: id } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger la prestation.'))
      return data
    },
  })
}

function useApresEcriture() {
  const queryClient = useQueryClient()
  return (prestation: Prestation) => {
    queryClient.setQueryData([...CLE, 'fiche', prestation.id], prestation)
    void queryClient.invalidateQueries({ queryKey: [...CLE, 'liste'] })
  }
}

/** POST /prestations ; 409 si une prestation active porte déjà la désignation. */
export function useCreerPrestation() {
  const apres = useApresEcriture()
  return useMutation<Prestation, EchecApi, Creation>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/prestations', { body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: apres,
  })
}

/** PATCH /prestations/{id} : modification, désactivation ou réactivation (`actif`). */
export function useModifierPrestation(id: string) {
  const apres = useApresEcriture()
  return useMutation<Prestation, EchecApi, MiseAJour>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.PATCH('/prestations/{prestation_id}', { params: { path: { prestation_id: id } }, body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: apres,
  })
}

/**
 * POST /catalogue/import-csv (US-23). Le schéma OpenAPI type le fichier en `string` (format
 * binary) : le corps réellement envoyé est le FormData produit par `bodySerializer`.
 */
export function useImporterCsv() {
  const queryClient = useQueryClient()
  return useMutation<ResultatImport, EchecApi, File>({
    mutationFn: async (fichier) => {
      const { data, error, response } = await api.POST('/catalogue/import-csv', {
        body: { fichier: fichier.name },
        bodySerializer: () => {
          const formulaire = new FormData()
          formulaire.append('fichier', fichier)
          return formulaire
        },
      })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: CLE }),
  })
}

/** GET /catalogue/modele-csv puis téléchargement (la route exige la session : pas de lien direct). */
export async function telechargerModele(): Promise<void> {
  const { data, error } = await api.GET('/catalogue/modele-csv', { parseAs: 'blob' })
  if (!data) throw new Error(messageErreur(error, 'Impossible de télécharger le modèle.'))
  telecharger(NOM_MODELE, data)
}
