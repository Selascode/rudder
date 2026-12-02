import { createContext, useContext } from 'react'

export type StatutSession = 'initialisation' | 'connecte' | 'deconnecte'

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
