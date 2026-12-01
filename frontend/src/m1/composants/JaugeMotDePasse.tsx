import { cx } from '../../ui/classes'
import { MOT_DE_PASSE_MIN } from '../schemas'

/** Score indicatif de 0 à 4 (longueur et variété) : aide à la saisie, pas une règle serveur. */
export function scoreMotDePasse(valeur: string): number {
  if (valeur.length < MOT_DE_PASSE_MIN) return valeur.length > 0 ? 1 : 0
  let score = 2
  if (valeur.length >= 14) score += 1
  if (/[0-9]/.test(valeur) && /[a-zA-Z]/.test(valeur) && /[^a-zA-Z0-9]/.test(valeur)) score += 1
  return score
}

const LIBELLES = ['', 'Trop court', 'Correct', 'Bon', 'Robuste']

/** Jauge à 4 segments de E02 (menthe / gris contrôle). */
export function JaugeMotDePasse({ valeur }: { valeur: string }) {
  const score = scoreMotDePasse(valeur)
  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex gap-1.5" aria-hidden="true">
        {[1, 2, 3, 4].map((i) => (
          <span key={i} className={cx('h-1 flex-1 rounded-full', i <= score ? 'bg-primary' : 'bg-border-control')} />
        ))}
      </div>
      <span>
        {score > 0 ? `${LIBELLES[score]} · ` : ''}
        {MOT_DE_PASSE_MIN} caractères minimum
      </span>
    </div>
  )
}
