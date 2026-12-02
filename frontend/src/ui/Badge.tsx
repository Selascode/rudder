import type { ReactNode } from 'react'
import { cx } from './classes'

type Ton = 'accent' | 'succes' | 'neutre'

const TONS: Record<Ton, string> = {
  accent: 'bg-primary-soft text-accent',
  succes: 'bg-success-bg text-success',
  neutre: 'bg-bg text-secondary',
}

/** Pastille de statut : 12 px SemiBold, forme pilule. */
export function Badge({ ton = 'accent', children }: { ton?: Ton; children: ReactNode }) {
  return <span className={cx('inline-flex items-center rounded-pill px-2.5 py-0.5 text-meta font-semibold', TONS[ton])}>{children}</span>
}

/** Fonction prévue mais pas encore disponible côté API (décision « A » de la tranche M1). */
export const BadgeBientot = () => <Badge ton="neutre">Bientôt</Badge>
