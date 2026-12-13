import { Link, useLocation } from 'react-router'
import { ETAPE_CLIENT, urlRevision } from '../m5/revision'
import { Icone } from '../ui/Icone'
import { estTerminee, useDemandes, useMarquerNotificationVue } from './requetes'

/**
 * Bandeau discret en haut des écrans connectés (US-11) : prévient dès qu'une dictée
 * passe en « Prêt à valider » ou « Erreur », tant qu'elle n'a pas été vue.
 */
export function BandeauNotifications() {
  const { pathname } = useLocation()
  const demandes = useDemandes()
  const marquerVue = useMarquerNotificationVue()

  const nonVue = demandes.data?.find(
    (d) =>
      estTerminee(d.statut) &&
      d.notification_vue_le == null &&
      !(d.statut === 'PRET' && d.devis_id && pathname.includes(d.devis_id)) &&
      !pathname.includes(d.id),
  )
  if (!nonVue) return null

  const pret = nonVue.statut === 'PRET' && nonVue.devis_id !== null
  const cible = pret && nonVue.devis_id ? urlRevision(nonVue.devis_id, ETAPE_CLIENT) : `/devis/dictees/${nonVue.id}`

  return (
    <div
      role="status"
      className={`border-b px-4 py-3 ${
        pret ? 'border-primary/40 bg-primary-soft text-text' : 'border-error/30 bg-error-bg text-error'
      }`}
    >
      <div className="mx-auto flex max-w-[480px] items-center gap-3 md:max-w-3xl lg:max-w-5xl">
        <Icone nom={pret ? 'cloche' : 'attention'} className={`size-5 shrink-0 ${pret ? 'text-accent' : 'text-error'}`} />
        <p className="min-w-0 flex-1 text-libelle font-bold">
          {pret ? 'Votre devis dicté est prêt à vérifier.' : 'Une dictée n’a pas pu être traitée.'}
        </p>
        <Link
          to={cible}
          onClick={() => marquerVue.mutate(nonVue.id)}
          className="flex h-12 shrink-0 items-center rounded-field bg-surface px-3 text-libelle font-bold text-text shadow-xs"
        >
          {pret ? 'Vérifier' : 'Voir'}
        </Link>
        <button
          type="button"
          aria-label="Fermer la notification"
          onClick={() => marquerVue.mutate(nonVue.id)}
          className="flex size-12 shrink-0 items-center justify-center rounded-field focus-visible:outline-2 focus-visible:outline-border-focus"
        >
          <Icone nom="croix" className="size-4 text-text" />
        </button>
      </div>
    </div>
  )
}
