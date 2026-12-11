import { Link, Navigate } from 'react-router'
import { useSession } from '../auth/contexte'
import { lireSessionConnue } from '../auth/sessionConnue'
import { Capture } from '../m2/pages/Capture'
import { consentementActif, useConsentements } from '../m1/requetes'
import { Chargement, EchecChargement } from '../ui/Etats'

/**
 * Point d'entrée unique de « Nouveau devis » (US-42) : sans consentement actif à la dictée,
 * redirige vers E27 ; sinon ouvre la capture (E08 / E09, M2). Hors ligne (DEC-042) : décide
 * avec le consentement lu lors de la dernière connexion ; E27 demande le réseau.
 */
export function NouveauDevis() {
  const { statut } = useSession()
  const consentements = useConsentements()

  if (statut === 'hors-ligne') {
    if (lireSessionConnue()?.dictee) return <Capture />
    return (
      <main className="mx-auto flex min-h-dvh max-w-[480px] flex-col gap-4 px-6 pt-16 md:max-w-2xl lg:max-w-4xl">
        <h1 className="text-ecran font-extrabold">Dictée indisponible</h1>
        <p className="text-corps text-secondary">
          Pour dicter, acceptez d’abord le traitement de vos dictées par l’IA : cela demande le réseau. Vous pourrez ensuite dicter même hors ligne.
        </p>
        <Link to="/accueil" className="flex h-12 items-center text-corps font-bold text-accent">
          Retour à l’accueil
        </Link>
      </main>
    )
  }
  if (consentements.isSuccess && !consentementActif(consentements.data, 'TRAITEMENT_VOCAL_IA')) {
    return <Navigate to="/consentement-dictee" replace />
  }
  if (consentements.isSuccess) return <Capture />
  return (
    <main className="mx-auto min-h-dvh max-w-[480px] bg-bg px-6 pt-16 md:max-w-2xl lg:max-w-4xl">
      {consentements.isPending && <Chargement />}
      {consentements.isError && <EchecChargement message={consentements.error.message} onReessayer={() => void consentements.refetch()} />}
    </main>
  )
}
