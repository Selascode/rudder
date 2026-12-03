import { Navigate } from 'react-router'
import { Capture } from '../m2/pages/Capture'
import { consentementActif, useConsentements } from '../m1/requetes'
import { Chargement, EchecChargement } from '../ui/Etats'

/**
 * Point d'entrée unique de « Nouveau devis » (US-42) : sans consentement actif à la dictée,
 * redirige vers E27 ; sinon ouvre la capture (E08 / E09, M2).
 */
export function NouveauDevis() {
  const consentements = useConsentements()

  if (consentements.isSuccess && !consentementActif(consentements.data, 'TRAITEMENT_VOCAL_IA')) {
    return <Navigate to="/consentement-dictee" replace />
  }
  if (consentements.isSuccess) return <Capture />
  return (
    <main className="mx-auto min-h-dvh max-w-[480px] bg-bg px-6 pt-16">
      {consentements.isPending && <Chargement />}
      {consentements.isError && <EchecChargement message={consentements.error.message} onReessayer={() => void consentements.refetch()} />}
    </main>
  )
}
