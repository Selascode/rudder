import { useEffect, useState } from 'react'
import { cx } from '../ui/classes'
import { Icone, type NomIcone } from '../ui/Icone'
import type { EtatEnregistreur } from './enregistreur'

/** Ce que l'IA sait relever (DEC-049, DEC-050) : de quoi guider l'artisan sans le freiner. */
export const REPERES: ReadonlyArray<{ icone: NomIcone; titre: string; exemple: string }> = [
  { icone: 'repertoire', titre: 'Client', exemple: 'Pour M. Martin, 12 rue des Lilas' },
  { icone: 'liste', titre: 'Travaux', exemple: 'Pose de carrelage, salle de bain' },
  { icone: 'grille', titre: 'Quantités', exemple: '12 m², 3 prises, 2 jours' },
  { icone: 'bulle', titre: 'Remarques', exemple: 'Accès par la cour, bâche à prévoir' },
]

/** Le repère mis en avant change toutes les 4 s pendant l'enregistrement. */
export const CADENCE_MS = 4000

/**
 * Antisèche de la dictée (E08, DEC-050) : quatre repères apparaissent en cascade quand
 * l'enregistrement démarre, l'un après l'autre mis en avant, et se replient à la fin. Simple
 * aide à la parole : aucune donnée, rien n'est envoyé. Animations coupées si le téléphone
 * demande moins de mouvement.
 */
export function Antiseche({ etat }: { etat: EtatEnregistreur }) {
  const visible = etat === 'enregistrement' || etat === 'pause'
  const [actif, setActif] = useState(0)

  useEffect(() => {
    if (etat !== 'enregistrement') return
    const minuterie = window.setInterval(() => setActif((i) => (i + 1) % REPERES.length), CADENCE_MS)
    return () => window.clearInterval(minuterie)
  }, [etat])

  return (
    <div
      aria-hidden={!visible}
      inert={!visible}
      className={cx(
        'grid w-full transition-[grid-template-rows,opacity] duration-300 ease-out motion-reduce:transition-none',
        visible ? 'grid-rows-[1fr] opacity-100' : 'grid-rows-[0fr] opacity-0',
      )}
    >
      <section aria-label="Pensez à dire" className="min-h-0 overflow-hidden">
        <p className="pb-2 text-center text-surtitre font-bold tracking-[0.08em] text-label uppercase">Pensez à dire</p>
        {/* Clé liée à la visibilité : la cascade rejoue à chaque nouvel enregistrement. */}
        <ul key={visible ? 'visible' : 'replie'} className="grid grid-cols-2 gap-2">
          {REPERES.map((r, i) => {
            const enAvant = etat === 'enregistrement' && i === actif
            return (
              <li
                key={r.titre}
                aria-current={enAvant ? 'true' : undefined}
                style={{ animationDelay: `${i * 90}ms` }}
                className={cx(
                  'flex min-h-14 items-start gap-2.5 rounded-cta border-[1.5px] px-3 py-2.5 transition-colors duration-500 motion-reduce:transition-none',
                  visible && 'animate-apparition motion-reduce:animate-none',
                  enAvant ? 'border-primary bg-primary-soft' : 'border-border bg-surface',
                )}
              >
                <Icone nom={r.icone} className={cx('mt-0.5 size-4 shrink-0', enAvant ? 'text-accent' : 'text-secondary')} />
                <span className="min-w-0">
                  <span className="block text-libelle font-extrabold text-text">{r.titre}</span>
                  <span className="block text-meta leading-snug font-medium text-secondary">{r.exemple}</span>
                </span>
              </li>
            )
          })}
        </ul>
      </section>
    </div>
  )
}
