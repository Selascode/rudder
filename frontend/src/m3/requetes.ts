import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import type { Prestation } from './catalogue'

type Creation = components['schemas']['PrestationCreate']
type MiseAJour = components['schemas']['PrestationUpdate']

const CLE = ['prestations'] as const

/** GET /prestations : actives par défaut, désactivées incluses sur demande (200 au plus). */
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
