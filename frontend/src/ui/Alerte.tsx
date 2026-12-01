import type { ReactNode } from 'react'
import { cx } from './classes'

type Ton = 'info' | 'succes' | 'alerte' | 'erreur'

const TONS: Record<Ton, string> = {
  info: 'bg-primary-soft text-text',
  succes: 'bg-success-bg text-success',
  alerte: 'bg-warning-bg text-warning-text', // #92400E : contraste AA pour un paragraphe (doc 05 §3)
  erreur: 'bg-error-bg text-error',
}

/** Encart d'information ou d'erreur. Les erreurs sont annoncées aux lecteurs d'écran. */
export function Alerte({ ton = 'info', children, className }: { ton?: Ton; children: ReactNode; className?: string }) {
  return (
    <div role={ton === 'erreur' ? 'alert' : 'status'} className={cx('rounded-field px-4 py-3 text-libelle font-semibold', TONS[ton], className)}>
      {children}
    </div>
  )
}
