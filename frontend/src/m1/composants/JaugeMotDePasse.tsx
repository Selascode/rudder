import { useEffect, useState } from 'react'
import { cx } from '../../ui/classes'
import { type Evaluation, evaluerMotDePasse, type Niveau } from '../robustesse'
import { MOT_DE_PASSE_MIN } from '../schemas'

const SEGMENTS: Record<Niveau, { remplis: number; couleur: string }> = {
  faible: { remplis: 1, couleur: 'bg-error' },
  moyen: { remplis: 2, couleur: 'bg-warning' },
  bon: { remplis: 3, couleur: 'bg-success' },
  excellent: { remplis: 4, couleur: 'bg-success-strong' },
}

/**
 * Jauge de robustesse (E02, E26) : 4 segments colorés ET un libellé texte annoncé aux
 * lecteurs d'écran (la couleur seule ne suffit pas). Indicative : elle ne bloque rien.
 */
export function JaugeMotDePasse({ valeur, motsDuContexte = [] }: { valeur: string; motsDuContexte?: string[] }) {
  const [evaluation, setEvaluation] = useState<Evaluation | null>(null)
  const contexte = motsDuContexte.join('\u0000')

  useEffect(() => {
    if (!valeur) {
      setEvaluation(null)
      return
    }
    let actif = true
    const minuteur = setTimeout(() => {
      void evaluerMotDePasse(valeur, contexte ? contexte.split('\u0000') : []).then((e) => {
        if (actif) setEvaluation(e)
      })
    }, 150)
    return () => {
      actif = false
      clearTimeout(minuteur)
    }
  }, [valeur, contexte])

  const segments = evaluation ? SEGMENTS[evaluation.niveau] : { remplis: 0, couleur: '' }

  return (
    <div className="flex flex-col gap-1.5">
      <div className="flex gap-1.5" aria-hidden="true">
        {[1, 2, 3, 4].map((i) => (
          <span key={i} className={cx('h-1 flex-1 rounded-full', i <= segments.remplis ? segments.couleur : 'bg-border-control')} />
        ))}
      </div>
      <p aria-live="polite" className="text-meta font-medium text-label">
        {evaluation ? (
          <>
            <span className="font-bold text-text">Robustesse : {evaluation.libelle}</span>
            {evaluation.conseil && ` · ${evaluation.conseil}`}
          </>
        ) : (
          `${MOT_DE_PASSE_MIN} caractères minimum`
        )}
      </p>
    </div>
  )
}
