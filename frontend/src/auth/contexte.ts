import { createContext, useContext } from 'react'

/** `hors-ligne` : session ouverte sans réseau sur ce téléphone, pour dicter seulement (DEC-042). */
export type StatutSession = 'initialisation' | 'connecte' | 'deconnecte' | 'hors-ligne'

export interface Session {
  statut: StatutSession
  /** Enregistre le jeton reçu de POST /auth/login. */
  connecter: (jetonAcces: string) => void
  /** Révoque la session côté API puis oublie le jeton et le cache. */
  deconnecter: () => Promise<void>
}

export const ContexteSession = createContext<Session | null>(null)

export function useSession(): Session {
  const session = useContext(ContexteSession)
  if (!session) throw new Error('useSession doit être utilisé dans <FournisseurSession>')
  return session
}

/** Retourne la session si un fournisseur est monté, sinon `null` (utile pour les hooks partagés). */
export function useSessionOptionnelle(): Session | null {
  return useContext(ContexteSession)
}
