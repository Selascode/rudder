import type { ReactNode } from 'react'
import { BandeauSombre } from './BandeauSombre'
import { Feuille } from './Feuille'

/** Gabarit des écrans publics : bandeau sombre + feuille blanche, largeur mobile centrée. */
export function EcranAccueil({ titre, sousTitre, children }: { titre: ReactNode; sousTitre?: ReactNode; children: ReactNode }) {
  return (
    <div className="mx-auto flex min-h-dvh max-w-[480px] flex-col bg-ink">
      <BandeauSombre titre={titre} sousTitre={sousTitre} />
      <Feuille>{children}</Feuille>
    </div>
  )
}
