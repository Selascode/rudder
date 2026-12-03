import { Link } from 'react-router'
import { Icone } from '../ui/Icone'
import { type Demande, useCaptures } from './file'
import { estTerminee, useDemandes } from './requetes'

export const LIBELLE_STATUT: Record<Demande['statut'], string> = {
  ATTENTE_ENVOI: 'En attente d’envoi',
  ENVOYE: 'En file d’attente',
  TRANSCRIPTION: 'Transcription en cours',
  EXTRACTION: 'Analyse en cours',
  PRET: 'Prêt à valider',
  ERREUR: 'En erreur',
}

/** Une erreur reste à suivre 7 jours : au-delà, l'audio est effacé (US-45) et l'artisan a avancé. */
const SUIVI_ERREUR_MS = 7 * 24 * 3600 * 1000

/** Dictée du serveur encore à suivre : en cours, ou en erreur récente. */
export const aSuivre = (d: Demande, maintenant = Date.now()) =>
  !estTerminee(d.statut) || (d.statut === 'ERREUR' && maintenant - Date.parse(d.created_at) < SUIVI_ERREUR_MS)

const pluriel = (n: number, mot: string, motPluriel = `${mot}s`) => `${n} ${n > 1 ? motPluriel : mot}`

/**
 * Bandeau de la liste des devis (DEC-040) : dictées restées sur le téléphone, en cours ou en
 * erreur. Absent quand il n'y a rien à suivre.
 */
export function BandeauDictees() {
  const captures = useCaptures()
  const demandes = useDemandes()
  const surTelephone = captures?.length ?? 0
  const suivies = demandes.data?.filter((d) => aSuivre(d)) ?? []
  const enErreur = suivies.filter((d) => d.statut === 'ERREUR').length + (captures?.filter((c) => c.etat === 'refusee').length ?? 0)
  const enCours = suivies.length - suivies.filter((d) => d.statut === 'ERREUR').length
  const enAttente = surTelephone - (captures?.filter((c) => c.etat === 'refusee').length ?? 0)

  const parties = [
    enAttente > 0 && `${pluriel(enAttente, 'dictée')} en attente d’envoi`,
    enCours > 0 && `${pluriel(enCours, 'dictée')} en cours`,
    enErreur > 0 && `${enErreur} en erreur`,
  ].filter((p): p is string => typeof p === 'string')
  if (parties.length === 0) return null

  return (
    <Link
      to="/devis/dictees"
      className={`flex min-h-14 items-center gap-3 rounded-card border px-4 py-3 focus-visible:outline-2 focus-visible:outline-border-focus ${enErreur > 0 ? 'border-error/40 bg-error-bg' : 'border-warning/40 bg-warning-bg'}`}
    >
      <Icone nom={enErreur > 0 ? 'interdit' : 'micro'} className={`size-5 shrink-0 ${enErreur > 0 ? 'text-error' : 'text-warning'}`} />
      <span className="min-w-0 flex-1 text-corps font-bold text-text">{parties.join(' · ')}</span>
      <Icone nom="chevron" className="size-5 text-secondary" />
    </Link>
  )
}
