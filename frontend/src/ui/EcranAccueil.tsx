import type { ReactNode } from 'react'
import { BandeauSombre } from './BandeauSombre'
import { Feuille } from './Feuille'

/** Gabarit des écrans d'accès : mobile vertical, tablette centré, PC en deux colonnes. */
export function EcranAccueil({ titre, sousTitre, children }: { titre: ReactNode; sousTitre?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col bg-ink md:max-w-2xl lg:grid lg:max-w-none lg:grid-cols-[minmax(0,0.92fr)_minmax(0,1.08fr)]">
      <BandeauSombre titre={titre} sousTitre={sousTitre} />
      <Feuille>{children}</Feuille>
    </div>
  )
}
