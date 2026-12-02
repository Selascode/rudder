import { cx } from './classes'

export interface Option<T extends string> {
  valeur: T
  libelle: string
  /** Pastille « Autre » : contour pointillé menthe (E05). */
  ouverte?: boolean
  desactivee?: boolean
}

interface Props<T extends string> {
  libelle: string
  options: Option<T>[]
  valeurs: T[]
  onChange: (valeurs: T[]) => void
  multiple?: boolean
  colonnes?: 2 | 3 | 4
}

/**
 * Pastilles de choix (E04, E05) : sélection bleu nuit, hauteur 48 px (zone tactile).
 * Choix simple par défaut (`role="radio"`), ou multiple (`role="checkbox"`).
 */
export function Pastilles<T extends string>({ libelle, options, valeurs, onChange, multiple = false, colonnes = 4 }: Props<T>) {
  const basculer = (v: T) => {
    if (!multiple) return onChange([v])
    onChange(valeurs.includes(v) ? valeurs.filter((x) => x !== v) : [...valeurs, v])
  }
  return (
    <div role={multiple ? 'group' : 'radiogroup'} aria-label={libelle} className={cx('grid gap-2', { 2: 'grid-cols-2', 3: 'grid-cols-3', 4: 'grid-cols-4' }[colonnes])}>
      {options.map((o) => {
        const choisie = valeurs.includes(o.valeur)
        return (
          <button
            key={o.valeur}
            type="button"
            role={multiple ? 'checkbox' : 'radio'}
            aria-checked={choisie}
            disabled={o.desactivee}
            onClick={() => basculer(o.valeur)}
            className={cx(
              'h-12 rounded-pill px-2 text-libelle font-bold transition-colors',
              'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
              'disabled:cursor-not-allowed disabled:opacity-50',
              choisie
                ? 'bg-ink text-on-ink'
                : o.ouverte
                  ? 'border-[1.5px] border-dashed border-primary bg-surface text-accent'
                  : 'border-[1.5px] border-border-control bg-surface text-text',
            )}
          >
            {o.libelle}
          </button>
        )
      })}
    </div>
  )
}
