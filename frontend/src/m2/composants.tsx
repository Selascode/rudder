import { cx } from '../ui/classes'
import { Icone } from '../ui/Icone'
import type { Demande } from './file'

/** Étapes de traitement (E08, E09, US-09) ; `local` : la dictée est encore sur le téléphone. */
type EtatEtape = 'faite' | 'en-cours' | 'attente' | 'echec' | 'a-envoyer'

interface Etape {
  libelle: string
  etat: EtatEtape
}

const LIBELLE_ETAT: Record<EtatEtape, string> = {
  faite: 'terminée',
  'en-cours': 'en cours',
  attente: 'à venir',
  echec: 'en échec',
  'a-envoyer': 'en attente du réseau',
}

/** Où en est la dictée, étape par étape. Erreur : l'étape fautive est celle qui n'a pas abouti. */
export function etapesDe(suivi: { local: true } | { local: false; demande: Pick<Demande, 'statut' | 'type_source'>; transcrite: boolean }): Etape[] {
  if (suivi.local) {
    return [
      { libelle: 'À envoyer', etat: 'a-envoyer' },
      { libelle: 'Transcription', etat: 'attente' },
      { libelle: 'Extraction', etat: 'attente' },
      { libelle: 'Prêt à valider', etat: 'attente' },
    ]
  }
  const { statut, type_source } = suivi.demande
  // Étapes : 0 envoi, 1 transcription (d'office faite pour l'écrit), 2 extraction, 3 prêt.
  const transcrite = type_source === 'ECRIT' || suivi.transcrite
  const { faites, ici }: { faites: number; ici: number } = {
    ATTENTE_ENVOI: { faites: 0, ici: 0 },
    ENVOYE: { faites: transcrite ? 2 : 1, ici: transcrite ? 2 : 1 },
    TRANSCRIPTION: { faites: 1, ici: 1 },
    EXTRACTION: { faites: 2, ici: 2 },
    PRET: { faites: 4, ici: 4 },
    ERREUR: { faites: transcrite ? 2 : 1, ici: transcrite ? 2 : 1 },
  }[statut]
  const etatDe = (i: number): EtatEtape => (i < faites ? 'faite' : i === ici ? (statut === 'ERREUR' ? 'echec' : 'en-cours') : 'attente')
  return ['Envoyé', 'Transcription', 'Extraction', 'Prêt à valider'].map((libelle, i) => ({ libelle, etat: etatDe(i) }))
}

const PASTILLE: Record<EtatEtape, string> = {
  faite: 'border-success bg-success text-surface',
  'en-cours': 'border-accent bg-surface text-accent',
  attente: 'border-border-control bg-surface',
  echec: 'border-error bg-error text-surface',
  'a-envoyer': 'border-warning bg-warning-bg text-warning',
}
const TEXTE: Record<EtatEtape, string> = {
  faite: 'text-success',
  'en-cours': 'text-text',
  attente: 'text-secondary',
  echec: 'text-error',
  'a-envoyer': 'text-warning-text',
}

export function EtapesTraitement({ etapes }: { etapes: Etape[] }) {
  return (
    <section aria-labelledby="etapes-titre" className="flex flex-col gap-3">
      <h2 id="etapes-titre" className="text-corps font-bold text-text">
        Étapes de traitement
      </h2>
      <ol className="grid grid-cols-4 gap-1">
        {etapes.map((etape, i) => (
          <li key={etape.libelle} aria-current={etape.etat === 'en-cours' || etape.etat === 'a-envoyer' ? 'step' : undefined} className="relative flex flex-col items-center gap-1.5 text-center">
            {i > 0 && <span aria-hidden="true" className={cx('absolute top-3.5 right-1/2 h-0.5 w-full -translate-x-3.5', etape.etat === 'faite' ? 'bg-success' : 'bg-border-control')} />}
            <span aria-hidden="true" className={cx('relative z-10 flex size-7 items-center justify-center rounded-full border-2', PASTILLE[etape.etat])}>
              {etape.etat === 'faite' && <Icone nom="coche" className="size-4 text-surface" />}
              {etape.etat === 'echec' && <Icone nom="croix" className="size-4 text-surface" />}
              {etape.etat === 'en-cours' && <Icone nom="chargement" className="size-4 animate-spin text-accent motion-reduce:animate-none" />}
              {etape.etat === 'a-envoyer' && <Icone nom="hors-ligne" className="size-4 text-warning" />}
            </span>
            <span className={cx('text-meta font-semibold', TEXTE[etape.etat])}>
              {etape.libelle}
              <span className="sr-only"> : {LIBELLE_ETAT[etape.etat]}</span>
            </span>
          </li>
        ))}
      </ol>
    </section>
  )
}
