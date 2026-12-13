import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Icone } from './Icone'

/**
 * En-tête bleu nuit des écrans de liste et de fiche (E16 à E19) : retour 48 px, action à
 * droite en option (« + Nouvelle »), titre d'écran et sous-titre.
 */
export function EnTeteEcran({ titre, sousTitre, retour, action, children }: {
  titre: string
  sousTitre?: ReactNode
  retour: string
  action?: ReactNode
  children?: ReactNode
}) {
  return (
    <header className="bg-ink px-6 pt-[max(3rem,calc(env(safe-area-inset-top)+1rem))] pb-7 text-on-ink">
      <div className="flex items-center justify-between gap-3">
        <Link to={retour} aria-label="Retour" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
          <Icone nom="retour" className="size-6 text-on-ink" />
        </Link>
        {action}
      </div>
      {children ?? (
        <>
          <h1 className="mt-4 text-ecran leading-tight font-extrabold">{titre}</h1>
          {sousTitre && <p className="mt-1 text-corps font-medium text-on-ink-muted">{sousTitre}</p>}
        </>
      )}
    </header>
  )
}

/** Action de l'en-tête (« + Nouvelle », « + Nouveau ») : pilule menthe, texte bleu nuit, 48 px. */
export function ActionEnTete({ vers, children }: { vers: string; children: ReactNode }) {
  return (
    <Link to={vers} className="flex h-12 items-center gap-1.5 rounded-cta bg-primary px-4 text-corps font-bold text-text">
      <Icone nom="plus" className="size-5 text-text" />
      {children}
    </Link>
  )
}
