import { useSessionOptionnelle } from '../auth/contexte'

export function useStatutSession() {
  return useSessionOptionnelle()?.statut ?? null
}
