import type { CSSProperties, ReactNode } from 'react'
import { cx } from '../../ui/classes'

/** Trame de plan des panneaux bleu nuit (même motif que BandeauSombre). */
const TRAME: CSSProperties = {
  backgroundImage:
    'linear-gradient(to right, rgb(255 255 255 / 0.05) 1px, transparent 1px), linear-gradient(to bottom, rgb(255 255 255 / 0.05) 1px, transparent 1px)',
  backgroundSize: '48px 44px',
}

/** Panneau latéral sombre du back-office (barre de navigation B01/B03, étapes de B02). */
export function PanneauSombre({ children, className }: { children: ReactNode; className?: string }) {
  return (
    <aside style={TRAME} className={cx('flex shrink-0 flex-col bg-ink text-on-ink', className)}>
      {children}
    </aside>
  )
}

/** Logotype officiel passé en blanc sur fond sombre (doc 05 §1). */
export function Logo() {
  return <img src="/assets/logo-rudder-full.svg" alt="Rudder" className="h-9 w-auto self-start brightness-0 invert" />
}
