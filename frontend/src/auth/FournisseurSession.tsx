import { useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import { viderCaptures } from '../m2/file'
import { ContexteSession, type Session, type StatutSession } from './contexte'
import { definirJeton, lireJeton, surChangementJeton } from './jeton'
import { rafraichirSession } from './rafraichir'

/** Restaure la session au démarrage (cookie de refresh) et suit l'état du jeton. */
export function FournisseurSession({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [statut, setStatut] = useState<StatutSession>(lireJeton() ? 'connecte' : 'initialisation')

  useEffect(() => {
    const desabonner = surChangementJeton((jeton) => setStatut(jeton ? 'connecte' : 'deconnecte'))
    if (!lireJeton()) {
      void rafraichirSession().then((jeton) => setStatut(jeton ? 'connecte' : 'deconnecte'))
    }
    return desabonner
  }, [])

  const session = useMemo<Session>(
    () => ({
      statut,
      connecter: (jetonAcces) => definirJeton(jetonAcces),
      deconnecter: async () => {
        await api.POST('/auth/logout').catch(() => undefined)
        definirJeton(null)
        queryClient.clear()
        // Dictées non envoyées effacées du téléphone (DEC-040, appareil partagé).
        await viderCaptures().catch(() => undefined)
      },
    }),
    [statut, queryClient],
  )

  return <ContexteSession.Provider value={session}>{children}</ContexteSession.Provider>
}
