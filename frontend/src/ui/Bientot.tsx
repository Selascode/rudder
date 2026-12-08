import type { ReactNode } from 'react'
import { BIENTOT, type IdBientot } from '../bientot'
import { cx } from './classes'
import { Icone, type NomIcone } from './Icone'

type Forme = 'bloc' | 'bouton' | 'pastille' | 'texte'

const FORMES: Record<Forme, string> = {
  // Ligne ou carte : icône, titre, sous-titre, badge à droite.
  bloc: 'flex min-h-14 w-full items-center gap-3 rounded-cta border-[1.5px] border-dashed border-border-control px-4 py-3',
  // Bouton d'action (CTA, raccourci) : mêmes dimensions qu'un bouton de la charte.
  bouton: 'inline-flex h-14 min-h-12 items-center justify-center gap-2 rounded-cta border-[1.5px] border-dashed border-border-control px-5 text-[17px] font-bold',
  // Pastille de filtre ou de choix (48 px).
  pastille: 'inline-flex h-12 shrink-0 items-center gap-2 rounded-pill border-[1.5px] border-dashed border-border-control px-3 text-libelle font-bold',
  // Mention dans un texte ou un titre de carte.
  texte: 'inline-flex min-h-12 items-center gap-2 text-libelle font-semibold',
}

/** Badge « Bientôt » : lu « Bientôt disponible » par les lecteurs d'écran. */
export function BadgeBientot() {
  return (
    <span className="inline-flex shrink-0 items-center rounded-pill border border-border-control bg-surface px-2.5 py-0.5 text-meta font-semibold text-secondary">
      Bientôt<span className="sr-only"> disponible</span>
    </span>
  )
}

/**
 * Fonctionnalité maquettée mais pas encore disponible (DEC-026) : structure grisée et badge
 * « Bientôt », jamais masquée. Aucune action, aucune navigation, aucun appel API : ce n'est
 * ni un lien ni un bouton actif (`aria-disabled="true"`). Les `children` ne décrivent que la
 * structure (titre, sous-titre générique, icône) : jamais de donnée inventée.
 * Chaque `id` est déclaré dans le registre `src/bientot.ts`.
 */
export function Bientot({ id, forme = 'bloc', icone, sousTitre, children, className }: {
  id: IdBientot
  forme?: Forme
  /** Forme « bloc » : icône et sous-titre générique (structure de la maquette). */
  icone?: NomIcone
  sousTitre?: string
  children?: ReactNode
  className?: string
}) {
  const libelle = BIENTOT[id]?.libelle ?? id
  const contenu = children ?? (forme !== 'bloc' ? <span>{libelle}</span> : (
    <>
      {icone && (
        <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-surface">
          <Icone nom={icone} className="size-5 text-secondary" />
        </span>
      )}
      <span className="min-w-0 flex-1">
        <span className="block text-corps font-bold">{libelle}</span>
        {sousTitre && <span className="block text-meta">{sousTitre}</span>}
      </span>
    </>
  ))
  return (
    <div
      role="group"
      aria-disabled="true"
      aria-label={`${libelle} : Bientôt disponible`}
      data-bientot={id}
      className={cx(
        // Couleur secondaire, opacité réduite mais texte lisible, fond neutre (CLAUDE.md §6).
        // relative : contient le texte sr-only du badge (sinon il élargit la page dans une rangée défilante).
        'relative cursor-not-allowed text-secondary opacity-90 select-none',
        forme !== 'texte' && 'bg-bg',
        FORMES[forme],
        className,
      )}
    >
      {contenu}
      <BadgeBientot />
    </div>
  )
}
