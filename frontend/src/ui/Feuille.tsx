import type { ReactNode } from 'react'

/** Feuille blanche montante (E01, E02) : coins hauts de 28 px sur mobile, panneau centré sur PC. */
export function Feuille({ children }: { children: ReactNode }) {
  return (
    <section className="relative -mt-6 flex-1 rounded-t-sheet bg-surface px-6 pt-8 pb-10 shadow-[0_-8px_32px_rgb(0_0_0/0.18)] lg:mt-0 lg:flex lg:flex-col lg:justify-center lg:rounded-none lg:px-12 lg:py-14 lg:shadow-none">
      <span aria-hidden="true" className="absolute top-2.5 left-1/2 h-1 w-10 -translate-x-1/2 rounded-full bg-border-control lg:hidden" />
      <div className="lg:mx-auto lg:w-full lg:max-w-md">{children}</div>
    </section>
  )
}
