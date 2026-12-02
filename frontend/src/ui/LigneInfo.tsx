import type { ReactNode } from 'react'
import { cx } from './classes'
import { Icone, type NomIcone } from './Icone'

/** Ligne icône + titre + sous-titre (E27, E28, E29), action ou badge à droite en option. */
export function LigneInfo({ icone, titre, sousTitre, droite, danger, encadree = false }: {
  icone: NomIcone
  titre: string
  sousTitre: ReactNode
  droite?: ReactNode
  danger?: boolean
  encadree?: boolean
}) {
  return (
    <div className={cx('flex min-h-14 items-center gap-3', encadree && 'rounded-cta border-[1.5px] border-border-control px-4 py-3')}>
      <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
        <Icone nom={icone} className={cx('size-5', danger ? 'text-error' : 'text-accent')} />
      </span>
      <div className="min-w-0 flex-1">
        <p className={cx('text-corps font-bold', danger ? 'text-error' : 'text-text')}>{titre}</p>
        <p className="text-meta text-secondary">{sousTitre}</p>
      </div>
      {droite}
    </div>
  )
}
