import { useQuery } from '@tanstack/react-query'
import { api } from '../api/client'
import { messageErreur } from '../api/erreurs'

export const CLE_MOI = ['moi'] as const

/** Utilisateur et entreprise courants (GET /me). */
export function useMoi() {
  return useQuery({
    queryKey: CLE_MOI,
    queryFn: async () => {
      const { data, error } = await api.GET('/me')
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}
