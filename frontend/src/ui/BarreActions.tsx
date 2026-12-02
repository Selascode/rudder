import type { ReactNode } from 'react'

/** Barre d'actions fixée en bas (maquette « Barre action ») : fond blanc, filet haut. */
export function BarreActions({ children }: { children: ReactNode }) {
  return (
    <div className="fixed inset-x-0 bottom-0 z-10 border-t border-border bg-surface">
      <div className="mx-auto flex max-w-[480px] gap-3 px-6 pt-3.5 pb-[max(1.5rem,env(safe-area-inset-bottom))]">{children}</div>
    </div>
  )
}
