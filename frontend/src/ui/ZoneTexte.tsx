import { forwardRef, type TextareaHTMLAttributes, useId } from 'react'
import { cx } from './classes'

interface Props extends TextareaHTMLAttributes<HTMLTextAreaElement> {
  libelle: string
  erreur?: string
}

/** Saisie sur plusieurs lignes (message de E13) : mêmes libellé, bordures et erreur que ChampTexte. */
export const ZoneTexte = forwardRef<HTMLTextAreaElement, Props>(function ZoneTexte({ libelle, erreur, className, id, rows = 6, ...props }, ref) {
  const autoId = useId()
  const champId = id ?? autoId
  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={champId} className="text-libelle font-semibold text-text">
        {libelle}
      </label>
      <textarea
        ref={ref}
        id={champId}
        rows={rows}
        aria-invalid={erreur ? true : undefined}
        aria-describedby={erreur ? `${champId}-erreur` : undefined}
        className={cx(
          'w-full resize-y rounded-field border-[1.5px] bg-surface px-4 py-3 text-base leading-snug font-medium text-text outline-none',
          'placeholder:text-secondary focus:border-2 focus:border-border-focus',
          erreur ? 'border-error' : 'border-border-control',
        )}
        {...props}
      />
      {erreur && (
        <p id={`${champId}-erreur`} className="text-libelle font-semibold text-error">
          {erreur}
        </p>
      )}
    </div>
  )
})
