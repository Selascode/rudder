import type { ReactNode } from 'react'
import { Bientot } from '../../ui/Bientot'
import { cx } from '../../ui/classes'
import { Icone } from '../../ui/Icone'

/** En-tête d'un écran du back-office : titre, compteurs, recherche et notifications. */
export function EnTete({ titre, sousTitre, recherche }: { titre: string; sousTitre?: ReactNode; recherche: ReactNode }) {
  return (
    <header className="flex items-start justify-between gap-6">
      <div className="min-w-0">
        <h1 className="text-[28px] leading-tight font-bold">{titre}</h1>
        {sousTitre && <p className="mt-1 text-corps font-medium text-secondary">{sousTitre}</p>}
      </div>
      <div className="flex shrink-0 items-center gap-3">
        <div className="w-80">{recherche}</div>
        {/* Maquette : cloche avec pastille rouge ; aucune notification en V1, donc aucun point. */}
        <Bientot id="b01.notifications" forme="pastille">
          <Icone nom="cloche" className="size-5 text-secondary" />
          <span className="sr-only">Notifications</span>
        </Bientot>
      </div>
    </header>
  )
}

/** Filtres en pilules (Tous / Actifs…, Tous / Équipe…) : choix unique, sélection bleu nuit. */
export function Filtres<T extends string>({ libelle, options, valeur, onChange }: {
  libelle: string
  options: Array<{ valeur: T | null; libelle: string }>
  valeur: T | null
  onChange: (valeur: T | null) => void
}) {
  return (
    <div role="radiogroup" aria-label={libelle} className="flex flex-wrap gap-2">
      {options.map((o) => {
        const choisie = o.valeur === valeur
        return (
          <button
            key={o.libelle}
            type="button"
            role="radio"
            aria-checked={choisie}
            onClick={() => onChange(o.valeur)}
            className={cx(
              'h-10 rounded-pill px-4 text-corps font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
              choisie ? 'bg-ink text-on-ink' : 'border-[1.5px] border-border-control bg-surface text-text',
            )}
          >
            {o.libelle}
          </button>
        )
      })}
    </div>
  )
}
