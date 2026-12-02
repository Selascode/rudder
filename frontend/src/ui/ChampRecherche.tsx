import type { InputHTMLAttributes } from 'react'
import { Icone } from './Icone'

/** Barre de recherche (E16 à E18) : 54 px, loupe, libellé accessible. */
export function ChampRecherche({ libelle, ...props }: { libelle: string } & Omit<InputHTMLAttributes<HTMLInputElement>, 'type'>) {
  return (
    <label className="flex h-[54px] items-center gap-3 rounded-field border-[1.5px] border-border-control bg-surface px-4 focus-within:border-2 focus-within:border-border-focus">
      <Icone nom="recherche" className="size-5 shrink-0 text-secondary" />
      <span className="sr-only">{libelle}</span>
      <input type="search" enterKeyHint="search" className="h-full min-w-0 flex-1 bg-transparent text-base font-medium text-text outline-none placeholder:text-secondary" {...props} />
    </label>
  )
}
