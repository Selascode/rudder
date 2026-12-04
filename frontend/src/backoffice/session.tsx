import { useQueryClient } from '@tanstack/react-query'
import { createContext, type ReactNode, useCallback, useContext, useEffect, useMemo, useState } from 'react'
import { messageErreur } from '../api/erreurs'
import { apiBo, jetonEquipe } from './api/client'
import type { components } from './api/schema'

export type Membre = components['schemas']['MembreOut']

export interface SessionEquipe {
  /** Membre connecté ; null : écran de connexion. */
  membre: Membre | null
  /** `expiree` : fin de session imposée (30 min ou 401), annoncée sur l'écran de connexion. */
  expiree: boolean
  connecter: (jeton: string, dureeSecondes: number) => Promise<void>
  deconnecter: () => void
}

export const ContexteEquipe = createContext<SessionEquipe | null>(null)

export function useSessionEquipe(): SessionEquipe {
  const session = useContext(ContexteEquipe)
  if (!session) throw new Error('useSessionEquipe doit être utilisé dans <FournisseurEquipe>')
  return session
}

/** Session du back-office : jeton en mémoire (client.ts), membre relu par GET /admin/moi. */
export function FournisseurEquipe({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [membre, setMembre] = useState<Membre | null>(null)
  const [expireA, setExpireA] = useState<number | null>(null)
  const [expiree, setExpiree] = useState(false)

  const fermer = useCallback(
    (imposee: boolean) => {
      jetonEquipe.effacer()
      setMembre(null)
      setExpireA(null)
      setExpiree(imposee)
      queryClient.clear()
    },
    [queryClient],
  )

  useEffect(() => jetonEquipe.ecouterExpiration(() => fermer(true)), [fermer])

  // Le jeton expire au bout de 30 min : la session se ferme d'elle-même, sans attendre un 401.
  useEffect(() => {
    if (expireA === null) return
    const minuteur = setTimeout(() => fermer(true), Math.max(0, expireA - Date.now()))
    return () => clearTimeout(minuteur)
  }, [expireA, fermer])

  const connecter = useCallback(async (jeton: string, dureeSecondes: number) => {
    jetonEquipe.definir(jeton)
    const { data, error } = await apiBo.GET('/admin/moi')
    if (!data) {
      jetonEquipe.effacer()
      throw new Error(messageErreur(error))
    }
    setExpiree(false)
    setExpireA(Date.now() + dureeSecondes * 1000)
    setMembre(data)
  }, [])

  const valeur = useMemo(() => ({ membre, expiree, connecter, deconnecter: () => fermer(false) }), [membre, expiree, connecter, fermer])
  return <ContexteEquipe.Provider value={valeur}>{children}</ContexteEquipe.Provider>
}
