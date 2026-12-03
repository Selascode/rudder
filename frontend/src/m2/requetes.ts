import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import type { Demande } from './file'

export type DemandeDetail = components['schemas']['DemandeDetail']
export type StatutDemande = Demande['statut']

export const CLE_DEMANDES = ['demandes'] as const
const cleDemande = (id: string) => [...CLE_DEMANDES, 'fiche', id] as const

/** Traitement terminé (dans un sens ou dans l'autre) : plus rien à attendre du worker. */
export const estTerminee = (statut: StatutDemande) => statut === 'PRET' || statut === 'ERREUR'

/** Intervalle de relecture d'une demande en cours de traitement (US-09). */
export const RELECTURE_MS = 2000

/** GET /demandes : 50 dictées les plus récentes, relues tant que l'une est en cours. */
export function useDemandes() {
  return useQuery({
    queryKey: [...CLE_DEMANDES, 'liste'],
    queryFn: async () => {
      const { data, error } = await api.GET('/demandes')
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger vos dictées.'))
      return data
    },
    refetchInterval: (query) => (query.state.data?.some((d) => !estTerminee(d.statut)) ? RELECTURE_MS : false),
  })
}

/** GET /demandes/{id} : relue toutes les 2 s jusqu'à « Prêt à valider » ou « Erreur ». */
export function useDemande(id: string) {
  return useQuery({
    queryKey: cleDemande(id),
    queryFn: async () => {
      const { data, error } = await api.GET('/demandes/{demande_id}', { params: { path: { demande_id: id } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de suivre cette dictée.'))
      return data
    },
    refetchInterval: (query) => (query.state.data && estTerminee(query.state.data.statut) ? false : RELECTURE_MS),
  })
}

/** POST /demandes/{id}/reessayer (US-09) : la dictée en erreur repart dans la file. */
export function useReessayer(id: string) {
  const queryClient = useQueryClient()
  return useMutation<DemandeDetail, EchecApi>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/demandes/{demande_id}/reessayer', { params: { path: { demande_id: id } } })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (demande) => {
      queryClient.setQueryData(cleDemande(id), demande)
      void queryClient.invalidateQueries({ queryKey: [...CLE_DEMANDES, 'liste'] })
    },
  })
}
