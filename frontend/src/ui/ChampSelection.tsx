import { forwardRef, type SelectHTMLAttributes, useId } from 'react'
import { cx } from './classes'

interface Props extends SelectHTMLAttributes<HTMLSelectElement> {
  libelle: string
  /** Texte seul (valeur = libellé) ou couple valeur / libellé (ex. code d'unité du MPD). */
  options: Array<string | { valeur: string; libelle: string }>
  erreur?: string
}

/** Liste déroulante au style des champs de la charte (54 px, bordure de contrôle). */
export const ChampSelection = forwardRef<HTMLSelectElement, Props>(function ChampSelection({ libelle, options, erreur, id, className, ...props }, ref) {
  const autoId = useId()
  const champId = id ?? autoId
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={champId} className="text-libelle font-semibold text-text">
        {libelle}
      </label>
      <select
        ref={ref}
        id={champId}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={erreur ? `${champId}-erreur` : undefined}
        className={cx(
          'h-[54px] rounded-field border-[1.5px] bg-surface px-4 text-base font-medium text-text outline-none focus:border-2 focus:border-border-focus',
          erreur ? 'border-error' : 'border-border-control',
        )}
        {...props}
      >
        <option value="">Choisir…</option>
        {options.map((o) => {
          const { valeur, libelle: texte } = typeof o === 'string' ? { valeur: o, libelle: o } : o
          return (
            <option key={valeur} value={valeur}>
              {texte}
            </option>
          )
        })}
      </select>
      {erreur && (
        <p id={`${champId}-erreur`} className="text-libelle font-semibold text-error">
          {erreur}
        </p>
      )}
    </div>
  )
})
