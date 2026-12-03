import type { ReactNode } from 'react'
import { cx } from './classes'

type Ton = 'accent' | 'succes' | 'neutre' | 'alerte' | 'erreur'

const TONS: Record<Ton, string> = {
  accent: 'bg-primary-soft text-accent',
  succes: 'bg-success-bg text-success',
  neutre: 'bg-bg text-secondary',
  alerte: 'bg-warning-bg text-warning-text',
  erreur: 'bg-error-bg text-error',
}

/** Pastille de statut : 12 px SemiBold, forme pilule. */
export function Badge({ ton = 'accent', children }: { ton?: Ton; children: ReactNode }) {
  return <span className={cx('inline-flex items-center rounded-pill px-2.5 py-0.5 text-meta font-semibold', TONS[ton])}>{children}</span>
}
