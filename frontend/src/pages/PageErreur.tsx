import { isRouteErrorResponse, useRouteError } from 'react-router'
import { Alerte } from '../ui/Alerte'
import { Bouton } from '../ui/Bouton'

/**
 * Garde-fou (errorElement de la route racine) : toute erreur de rendu ou de route affiche
 * cet écran au lieu d'une page blanche. Le détail technique n'est montré qu'en développement.
 */
export function PageErreur() {
  const erreur = useRouteError()
  const detail = isRouteErrorResponse(erreur) ? `${erreur.status} ${erreur.statusText}` : erreur instanceof Error ? erreur.message : String(erreur)

  return (
    <main className="mx-auto flex min-h-dvh max-w-[480px] flex-col justify-center gap-5 px-6 py-16 md:max-w-xl">
      <h1 className="text-ecran leading-tight font-extrabold">Une erreur est survenue</h1>
      <p className="text-corps font-medium text-secondary">
        Cet écran n’a pas pu s’afficher. Vos données enregistrées ne sont pas perdues.
      </p>
      {import.meta.env.DEV && <Alerte ton="erreur">{detail}</Alerte>}
      <Bouton pleineLargeur onClick={() => window.location.reload()}>
        Recharger la page
      </Bouton>
      {/* Lien natif : recharge l'application et repart d'un état propre. */}
      <a href="/accueil" className="flex h-12 items-center justify-center text-corps font-bold text-accent">
        Retour à l’accueil
      </a>
    </main>
  )
}
