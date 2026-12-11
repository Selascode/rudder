import type { ReactNode } from 'react'
import { Link, Navigate, useLocation } from 'react-router'
import { conditionsAcceptees, useConsentements } from '../m1/requetes'
import { BandeauNotifications } from '../m2/BandeauNotifications'
import { SynchroDictees } from '../m2/SynchroDictees'
import { SynchroHorsLigne } from '../horsLigne/SynchroHorsLigne'
import { BoutonFeedbackBeta } from '../ui/BoutonFeedbackBeta'
import { GabaritApplication } from '../ui/GabaritApplication'
import { Icone } from '../ui/Icone'
import { useSession } from './contexte'

/** Hors ligne (DEC-042) : rappel permanent, en haut des écrans ouverts sans réseau. */
function BandeauHorsLigne() {
  return (
    <p role="status" className="flex items-center gap-2 bg-warning-bg px-6 py-2 text-meta font-semibold text-warning-text">
      <Icone nom="hors-ligne" className="size-4 shrink-0 text-warning" />
      Hors ligne : vos dictées restent sur ce téléphone et partiront au retour du réseau.
    </p>
  )
}

/** Écran qui a besoin du serveur, ouvert sans réseau : on le dit et on propose la dictée. */
function EcranHorsLigne() {
  return (
    <main className="mx-auto flex min-h-dvh max-w-[480px] flex-col gap-4 px-6 pt-16 md:max-w-2xl lg:max-w-4xl">
      <h1 className="text-ecran font-extrabold">Indisponible hors ligne</h1>
      <p className="text-corps text-secondary">Cet écran a besoin du réseau. La dictée et vos listes synchronisées restent accessibles.</p>
      <Link
        to="/devis/nouveau"
        className="flex h-14 items-center justify-center rounded-cta bg-primary text-[17px] font-bold text-text shadow-[0_8px_20px_rgb(67_191_162/0.4)] focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
      >
        Nouvelle dictée
      </Link>
      <Link to="/devis/dictees" className="flex h-12 items-center justify-center text-corps font-bold text-accent">
        Mes dictées
      </Link>
      <Link to="/devis" className="flex h-12 items-center justify-center text-corps font-bold text-accent">
        Mes devis (hors ligne)
      </Link>
      <Link to="/accueil" className="flex h-12 items-center justify-center text-corps font-bold text-accent">
        Accueil
      </Link>
    </main>
  )
}

/**
 * Porte des conditions (US-42, US-47) : un compte préparé par l'équipe n'a encore accepté ni
 * les CGU ni la politique de confidentialité ; tout écran renvoie alors vers leur acceptation.
 * Lecture impossible (réseau) : pas de blocage ici, l'API refuse déjà la dictée sans eux.
 */
function PorteConditions({ children }: { children: ReactNode }) {
  const consentements = useConsentements()
  const location = useLocation()
  const acceptees = consentements.isSuccess && conditionsAcceptees(consentements.data)
  if (consentements.isSuccess && !acceptees) {
    return <Navigate to="/conditions" replace state={{ depuis: location.pathname }} />
  }
  return (
    <>
      {acceptees && <BandeauNotifications />}
      {children}
    </>
  )
}

/**
 * N'affiche l'écran qu'une fois la session confirmée ; sinon renvoie vers la connexion.
 * Session confirmée : les dictées restées sur le téléphone partent (US-10). Hors ligne
 * (DEC-042) : seuls les écrans `horsLigne` (accueil, dictée) s'ouvrent.
 */
export function RouteProtegee({
  children,
  horsLigne = false,
  sansPorte = false,
}: {
  children: ReactNode
  horsLigne?: boolean
  /** L'écran d'acceptation des conditions lui-même. */
  sansPorte?: boolean
}) {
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
  if (statut === 'hors-ligne') {
    return (
      <GabaritApplication>
        <BandeauHorsLigne />
        {horsLigne ? children : <EcranHorsLigne />}
      </GabaritApplication>
    )
  }
  return (
    <GabaritApplication>
      <SynchroDictees />
      <SynchroHorsLigne />
      {sansPorte ? children : <PorteConditions>{children}</PorteConditions>}
      <BoutonFeedbackBeta />
    </GabaritApplication>
  )
}
