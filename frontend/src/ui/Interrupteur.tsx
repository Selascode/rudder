import type { ReactNode } from 'react'
import { cx } from './classes'

/** Interrupteur (E05 « Demander un acompte ») : zone tactile 48 px, `role="switch"`. */
export function Interrupteur({ libelle, description, actif, onChange, desactive, suffixe }: {
  libelle: string
  description?: string
  actif: boolean
  onChange?: (actif: boolean) => void
  desactive?: boolean
  suffixe?: ReactNode
}) {
  return (
    <div className="flex min-h-12 items-center justify-between gap-3">
      <div>
        <p className="flex items-center gap-2 text-corps font-bold text-text">
          {libelle} {suffixe}
        </p>
        {description && <p className="text-meta text-secondary">{description}</p>}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={actif}
        aria-label={libelle}
        disabled={desactive}
        onClick={() => onChange?.(!actif)}
        className="flex h-12 w-14 shrink-0 items-center justify-center disabled:cursor-not-allowed disabled:opacity-50"
      >
        <span className={cx('relative h-7 w-12 rounded-pill transition-colors', actif ? 'bg-primary' : 'bg-border-control')}>
          <span className={cx('absolute top-0.5 size-6 rounded-full bg-surface shadow transition-all', actif ? 'left-[22px]' : 'left-0.5')} />
        </span>
      </button>
    </div>
  )
}
