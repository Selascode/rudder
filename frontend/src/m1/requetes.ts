import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import type { components } from '../api/schema'
import { messageErreur } from '../api/erreurs'

export const CLE_MOI = ['moi'] as const

/** Utilisateur et entreprise courants (GET /me). */
export async function chargerMoi() {
  const { data, error } = await api.GET('/me')
  if (!data) throw new Error(messageErreur(error))
  return data
}

export function useMoi() {
  return useQuery({ queryKey: CLE_MOI, queryFn: chargerMoi })
}

export type MiseAJourEntreprise = components['schemas']['EntrepriseUpdate']
export type Entreprise = components['schemas']['EntrepriseOut']

/** Erreur de PATCH /entreprise : statut HTTP et corps (detail) pour l'affichage par champ. */
export interface EchecApi {
  statut: number
  erreur: unknown
}

/** PATCH /entreprise (mise à jour partielle) ; met à jour le cache de GET /me. */
export function useModifierEntreprise() {
  const queryClient = useQueryClient()
  return useMutation<Entreprise, EchecApi, MiseAJourEntreprise>({
    mutationFn: async (champs) => {
      const { data, error, response } = await api.PATCH('/entreprise', { body: champs })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (entreprise) => {
      queryClient.setQueryData(CLE_MOI, (moi: { utilisateur: unknown; entreprise: Entreprise } | undefined) => (moi ? { ...moi, entreprise } : moi))
    },
  })
}
