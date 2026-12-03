import type { ComponentProps } from 'react'
import { cx } from './classes'

type Variante = 'primaire' | 'secondaire'

// ComponentProps (React 19) : inclut `ref`, transmis au <button> avec les autres props.
interface Props extends ComponentProps<'button'> {
  variante?: Variante
  enCours?: boolean
  pleineLargeur?: boolean
}

const STYLES: Record<Variante, string> = {
  // CTA de la maquette : menthe, texte bleu nuit (jamais blanc sur #43BFA2), ombre menthe.
  primaire: 'bg-primary text-text shadow-[0_8px_20px_rgb(67_191_162/0.4)] disabled:shadow-none',
  secondaire: 'border-[1.5px] border-text bg-surface text-text',
}

/** Bouton de la charte : 56 px de haut (zone tactile ≥ 48 px), rayon CTA. */
export function Bouton({ variante = 'primaire', enCours = false, pleineLargeur = false, className, children, disabled, ...props }: Props) {
  return (
    <button
      type="button"
      {...props}
      disabled={disabled || enCours}
      aria-busy={enCours || undefined}
      className={cx(
        'inline-flex h-14 min-h-12 items-center justify-center gap-2 rounded-cta px-6 text-[17px] font-bold',
        'transition-opacity focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
        'disabled:cursor-not-allowed disabled:opacity-50',
        STYLES[variante],
        pleineLargeur && 'w-full',
        className,
      )}
    >
      {enCours ? 'Patientez…' : children}
    </button>
  )
}
