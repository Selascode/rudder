import type { ReactNode } from 'react'

/**
 * En-tête bleu nuit des écrans d'accueil (E01, E02, E23–E26) : trame de plan, logo officiel
 * passé en blanc (doc 05 §1, logotype blanc sur fond sombre), titre et sous-titre.
 */
export function BandeauSombre({ titre, sousTitre }: { titre: ReactNode; sousTitre?: ReactNode }) {
  return (
    <header
      className="px-6 pt-16 pb-14 text-on-ink"
      style={{
        backgroundImage:
          'linear-gradient(to right, rgb(255 255 255 / 0.05) 1px, transparent 1px), linear-gradient(to bottom, rgb(255 255 255 / 0.05) 1px, transparent 1px)',
        backgroundSize: '48px 44px',
      }}
    >
      <img src="/assets/logo-rudder-full.svg" alt="Rudder" className="h-10 w-auto brightness-0 invert" />
      <h1 className="mt-10 text-[28px] leading-tight font-bold whitespace-pre-line">{titre}</h1>
      {sousTitre && <p className="mt-3 text-[15px] font-medium text-on-ink-muted">{sousTitre}</p>}
    </header>
  )
}
