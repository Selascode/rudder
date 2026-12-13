import type { ReactNode } from 'react'

/**
 * En-tête bleu nuit des écrans d'accueil (E01, E02, E23–E26) : trame de plan, logo officiel
 * passé en blanc (doc 05 §1, logotype blanc sur fond sombre), titre et sous-titre.
 */
export function BandeauSombre({ titre, sousTitre }: { titre: ReactNode; sousTitre?: ReactNode }) {
  return (
    <header
      className="px-6 pt-[max(4rem,calc(env(safe-area-inset-top)+2rem))] pb-14 text-on-ink lg:flex lg:flex-col lg:justify-center lg:px-14 lg:py-16"
      style={{
        backgroundImage:
          'linear-gradient(to right, rgb(255 255 255 / 0.05) 1px, transparent 1px), linear-gradient(to bottom, rgb(255 255 255 / 0.05) 1px, transparent 1px)',
        backgroundSize: '48px 44px',
      }}
    >
      <div className="lg:mx-auto lg:w-full lg:max-w-md">
        <img src="/assets/logo-rudder-full.svg" alt="Rudder" className="h-10 w-auto brightness-0 invert lg:h-12" />
        <h1 className="mt-10 text-[28px] leading-tight font-bold whitespace-pre-line lg:text-[40px]">{titre}</h1>
        {sousTitre && <p className="mt-3 text-[15px] font-medium text-on-ink-muted lg:text-base">{sousTitre}</p>}
      </div>
    </header>
  )
}
