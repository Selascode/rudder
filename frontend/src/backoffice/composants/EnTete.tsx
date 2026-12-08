import { type ReactNode, useState } from 'react'
import { Link } from 'react-router'
import { cx } from '../../ui/classes'
import { Icone } from '../../ui/Icone'
import { dateHeure } from '../libelles'
import { useMarquerNotificationsLues, useNotificationsBo } from '../requetes'

function ClocheNotifications() {
  const [ouvert, setOuvert] = useState(false)
  const notifications = useNotificationsBo()
  const marquerLues = useMarquerNotificationsLues()
  const nonLues = notifications.data?.non_lues ?? 0
  const liste = notifications.data?.notifications ?? []

  return (
    <div className="relative">
      <button
        type="button"
        aria-label={nonLues > 0 ? `Notifications (${nonLues} non lues)` : 'Notifications'}
        aria-expanded={ouvert}
        onClick={() => setOuvert((v) => !v)}
        className="relative flex size-12 items-center justify-center rounded-field border-[1.5px] border-border-control bg-surface text-text focus-visible:outline-2 focus-visible:outline-border-focus"
      >
        <Icone nom="cloche" className="size-5 text-text" />
        {nonLues > 0 && (
          <span className="absolute -top-1 -right-1 flex min-w-5 items-center justify-center rounded-pill bg-error px-1.5 text-[11px] font-extrabold text-surface">
            {nonLues > 9 ? '9+' : nonLues}
          </span>
        )}
      </button>

      {ouvert && (
        <div
          role="dialog"
          aria-label="Notifications"
          className="absolute right-0 z-30 mt-2 flex w-96 flex-col gap-3 rounded-card border border-border bg-surface p-4 shadow-[0_12px_32px_rgb(23_36_58/0.16)]"
        >
          <div className="flex items-center justify-between gap-2">
            <h2 className="text-section font-bold">Notifications</h2>
            {nonLues > 0 && (
              <button
                type="button"
                disabled={marquerLues.isPending}
                onClick={() => marquerLues.mutate()}
                className="text-meta font-bold text-accent underline"
              >
                Tout marquer comme lu
              </button>
            )}
          </div>
          {liste.length === 0 ? (
            <p className="py-3 text-libelle text-secondary">Aucune alerte en cours.</p>
          ) : (
            <ul className="flex max-h-80 flex-col gap-2 overflow-y-auto">
              {liste.map((n) => (
                <li key={n.id}>
                  <Link
                    to={`/pilotes?pilote=${n.entreprise_id}`}
                    onClick={() => setOuvert(false)}
                    className={cx(
                      'block rounded-field border p-3 transition-colors hover:bg-bg',
                      n.lue ? 'border-border bg-surface' : 'border-accent bg-primary-soft',
                    )}
                  >
                    <p className="text-libelle font-bold text-text">{n.titre}</p>
                    <p className="text-meta text-secondary">{n.detail}</p>
                    <p className="mt-1 text-[11px] text-label">{dateHeure(n.horodatage)}</p>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  )
}

/** En-tête d'un écran du back-office : titre, compteurs, recherche et notifications. */
export function EnTete({ titre, sousTitre, recherche }: { titre: string; sousTitre?: ReactNode; recherche: ReactNode }) {
  return (
    <header className="flex items-start justify-between gap-6">
      <div className="min-w-0">
        <h1 className="text-[28px] leading-tight font-bold">{titre}</h1>
        {sousTitre && <p className="mt-1 text-corps font-medium text-secondary">{sousTitre}</p>}
      </div>
      <div className="flex shrink-0 items-center gap-3">
        <div className="w-80">{recherche}</div>
        <ClocheNotifications />
      </div>
    </header>
  )
}

/** Filtres en pilules (Tous / Actifs…, Tous / Équipe…) : choix unique, sélection bleu nuit. */
export function Filtres<T extends string>({ libelle, options, valeur, onChange }: {
  libelle: string
  options: Array<{ valeur: T | null; libelle: string }>
  valeur: T | null
  onChange: (valeur: T | null) => void
}) {
  return (
    <div role="radiogroup" aria-label={libelle} className="flex flex-wrap gap-2">
      {options.map((o) => {
        const choisie = o.valeur === valeur
        return (
          <button
            key={o.libelle}
            type="button"
            role="radio"
            aria-checked={choisie}
            onClick={() => onChange(o.valeur)}
            className={cx(
              'h-10 rounded-pill px-4 text-corps font-semibold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
              choisie ? 'bg-ink text-on-ink' : 'border-[1.5px] border-border-control bg-surface text-text',
            )}
          >
            {o.libelle}
          </button>
        )
      })}
    </div>
  )
}
