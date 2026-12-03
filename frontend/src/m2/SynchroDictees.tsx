import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'
import { synchroniser } from './file'
import { CLE_DEMANDES } from './requetes'

/**
 * Envoi automatique des dictées gardées sur le téléphone (US-10) : à l'ouverture d'un écran
 * connecté et au retour du réseau. Rendu dans les écrans protégés : session disponible.
 */
export function SynchroDictees() {
  const queryClient = useQueryClient()
  useEffect(() => {
    const lancer = () => {
      synchroniser()
        .then((recues) => {
          if (recues.size > 0) void queryClient.invalidateQueries({ queryKey: CLE_DEMANDES })
        })
        .catch(() => undefined) // stockage local indisponible : rien à envoyer
    }
    lancer()
    window.addEventListener('online', lancer)
    return () => window.removeEventListener('online', lancer)
  }, [queryClient])
  return null
}
