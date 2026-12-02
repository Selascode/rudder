import { forwardRef, type InputHTMLAttributes, type ReactNode, useId, useState } from 'react'
import { cx } from './classes'

interface Props extends InputHTMLAttributes<HTMLInputElement> {
  libelle: string
  erreur?: string
  aide?: ReactNode
}

/**
 * Champ de saisie de la charte (E01 / E02) : libellé 13 px SemiBold, saisie 54 px,
 * bordure de contrôle, bordure menthe 2 px au focus, message d'erreur relié (aria).
 * Pour un mot de passe, un bouton « Afficher / Masquer » de 48 px est ajouté.
 */
export const ChampTexte = forwardRef<HTMLInputElement, Props>(function ChampTexte(
  { libelle, erreur, aide, type = 'text', className, id, ...props },
  ref,
) {
  const autoId = useId()
  const champId = id ?? autoId
  const [visible, setVisible] = useState(false)
  const estMotDePasse = type === 'password'
  const descriptions = [erreur && `${champId}-erreur`, aide && `${champId}-aide`].filter(Boolean).join(' ') || undefined

  return (
    <div className={cx('flex flex-col gap-1.5', className)}>
      <label htmlFor={champId} className="text-libelle font-semibold text-text">
        {libelle}
      </label>
      <div
        className={cx(
          'flex h-[54px] items-center rounded-field border-[1.5px] bg-surface',
          'focus-within:border-2 focus-within:border-border-focus',
          erreur ? 'border-error' : 'border-border-control',
        )}
      >
        <input
          ref={ref}
          id={champId}
          type={estMotDePasse && visible ? 'text' : type}
          aria-invalid={erreur ? true : undefined}
          aria-describedby={descriptions}
          className="h-full min-w-0 flex-1 bg-transparent px-4 text-base font-medium text-text outline-none placeholder:text-secondary"
          {...props}
        />
        {estMotDePasse && (
          <button
            type="button"
            onClick={() => setVisible((v) => !v)}
            aria-pressed={visible}
            className="h-12 min-w-12 px-3 text-libelle font-semibold text-accent"
          >
            {visible ? 'Masquer' : 'Afficher'}
          </button>
        )}
      </div>
      {aide && (
        <div id={`${champId}-aide`} className="text-meta text-label">
          {aide}
        </div>
      )}
      {erreur && (
        <p id={`${champId}-erreur`} className="text-libelle font-semibold text-error">
          {erreur}
        </p>
      )}
    </div>
  )
})
