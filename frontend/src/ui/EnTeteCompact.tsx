import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { Icone } from './Icone'

/** En-tête bleu nuit compact (E27, E28, E10) : bouton retour 48 px, titre, statut, action à droite (menu ⋮). */
export function EnTeteCompact({ titre, statut, retour, action }: { titre: string; statut: string; retour: string; action?: ReactNode }) {
  return (
    <header className="flex items-center gap-3 bg-ink px-4 pt-[max(3rem,calc(env(safe-area-inset-top)+1rem))] pb-5 text-on-ink">
      <Link to={retour} aria-label="Retour" className="flex size-12 shrink-0 items-center justify-center rounded-field bg-on-ink-surface">
        <Icone nom="retour" className="size-6 text-on-ink" />
      </Link>
      <div className="min-w-0 flex-1 text-center">
        <p className="truncate text-[17px] font-bold">{titre}</p>
        <p className="text-meta font-medium text-on-ink-muted">
          <span aria-hidden="true" className="mr-1.5 inline-block size-1.5 rounded-full bg-warning align-middle" />
          {statut}
        </p>
      </div>
      {action ?? <span className="size-12 shrink-0" aria-hidden="true" />}
    </header>
  )
}
