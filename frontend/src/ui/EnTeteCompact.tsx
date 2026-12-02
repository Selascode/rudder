import { Link } from 'react-router'
import { Icone } from './Icone'

/** En-tête bleu nuit compact (E27, E28) : bouton retour 48 px, titre et statut. */
export function EnTeteCompact({ titre, statut, retour }: { titre: string; statut: string; retour: string }) {
  return (
    <header className="flex items-center gap-3 bg-ink px-4 pt-12 pb-5 text-on-ink">
      <Link to={retour} aria-label="Retour" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
        <Icone nom="retour" className="size-6 text-on-ink" />
      </Link>
      <div className="flex-1 text-center">
        <p className="text-[17px] font-bold">{titre}</p>
        <p className="text-meta font-medium text-on-ink-muted">
          <span aria-hidden="true" className="mr-1.5 inline-block size-1.5 rounded-full bg-warning align-middle" />
          {statut}
        </p>
      </div>
      <span className="size-12" aria-hidden="true" />
    </header>
  )
}
