import type { ReactNode } from 'react'
import { cx } from './classes'

/** Carte blanche de la maquette, avec surtitre en capitales (« IDENTITÉ », « CONTRAT »). */
export function Carte({ titre, action, children, className }: { titre?: string; action?: ReactNode; children: ReactNode; className?: string }) {
  return (
    <section className={cx('rounded-card border border-border bg-surface p-5 shadow-[0_2px_8px_rgb(23_36_58/0.04)]', className)}>
      {(titre || action) && (
        <div className="mb-4 flex items-center justify-between gap-3">
          {titre && <h2 className="text-surtitre font-bold tracking-wider text-label uppercase">{titre}</h2>}
          {action}
        </div>
      )}
      <div className="flex flex-col gap-4">{children}</div>
    </section>
  )
}
