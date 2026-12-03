import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'
import { SynchroDictees } from '../m2/SynchroDictees'
import { useSession } from './contexte'

/**
 * N'affiche l'écran qu'une fois la session confirmée ; sinon renvoie vers la connexion.
 * Session confirmée : les dictées restées sur le téléphone partent (US-10).
 */
export function RouteProtegee({ children }: { children: ReactNode }) {
  const { statut } = useSession()
  const location = useLocation()
  if (statut === 'initialisation') {
    return (
      <p role="status" className="p-8 text-center text-corps text-secondary">
        Chargement…
      </p>
    )
  }
  if (statut === 'deconnecte') return <Navigate to="/connexion" replace state={{ depuis: location.pathname }} />
  return (
    <>
      <SynchroDictees />
      {children}
    </>
  )
}
