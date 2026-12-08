import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'

export type Intervention = components['schemas']['InterventionOut']
export type StatutIntervention = Intervention['statut']
type Creation = components['schemas']['InterventionCreate']
type MiseAJour = components['schemas']['InterventionUpdate']

const CLE = ['planning'] as const
const echec = (statut: number, erreur: unknown): EchecApi => ({ statut, erreur })

export function useInterventions({ du, au }: { du?: string; au?: string } = {}) {
  return useQuery({
    queryKey: [...CLE, 'liste', { du, au }],
    queryFn: async () => {
      const { data, error } = await api.GET('/interventions', { params: { query: { du, au } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger le planning.'))
      return data
    },
  })
}

export function useCompteurPlanningJour(actif: boolean) {
  return useQuery({
    enabled: actif,
    queryKey: [...CLE, 'compteur-jour'],
    refetchOnMount: 'always',
    queryFn: async () => {
      const { data, error } = await api.GET('/interventions/compteur-jour')
      if (!data) throw new Error(messageErreur(error, 'Impossible de compter les interventions du jour.'))
      return data.aujourd_hui
    },
  })
}

export function useCreerIntervention() {
  const qc = useQueryClient()
  return useMutation<Intervention, EchecApi, Creation>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/interventions', { body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: CLE }),
  })
}

export function useModifierIntervention() {
  const qc = useQueryClient()
  return useMutation<Intervention, EchecApi, { id: string; corps: MiseAJour }>({
    mutationFn: async ({ id, corps }) => {
      const { data, error, response } = await api.PATCH('/interventions/{intervention_id}', {
        params: { path: { intervention_id: id } },
        body: corps,
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: CLE }),
  })
}

export function useSupprimerIntervention() {
  const qc = useQueryClient()
  return useMutation<void, EchecApi, string>({
    mutationFn: async (id) => {
      const { error, response } = await api.DELETE('/interventions/{intervention_id}', {
        params: { path: { intervention_id: id } },
      })
      if (!response.ok) throw echec(response.status, error)
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: CLE }),
  })
}

export function useTelechargerCalendrierIcs() {
  return useMutation<Blob, Error, { du?: string; au?: string } | undefined>({
    mutationFn: async (plage) => {
      const { data, error } = await api.GET('/interventions/calendrier.ics', {
        params: { query: plage },
        parseAs: 'blob',
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de générer le calendrier (.ics).'))
      return data
    },
  })
}
