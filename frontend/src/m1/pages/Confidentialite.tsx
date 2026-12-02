import { Link } from 'react-router'
import { Badge, BadgeBientot } from '../../ui/Badge'
import { Carte } from '../../ui/Carte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { LigneInfo } from '../../ui/LigneInfo'
import { consentementActif, useConsentements } from '../requetes'

const dateFr = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { timeZone: 'Europe/Paris' })

/**
 * E29 — Confidentialité et données (US-43). Contenu informatif provisoire, à faire valider
 * par un professionnel avant production (RG_07). Export, suppression du compte et retrait
 * du consentement : « Bientôt » (aucune route API à ce jour).
 */
export function Confidentialite() {
  const consentements = useConsentements()
  const dictee = consentementActif(consentements.data, 'TRAITEMENT_VOCAL_IA')
  const cgu = consentementActif(consentements.data, 'CGU')
  const politique = consentementActif(consentements.data, 'POLITIQUE_CONFIDENTIALITE')

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg">
      <header className="bg-ink px-6 pt-12 pb-6 text-on-ink">
        <Link to="/accueil" aria-label="Retour" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
          <Icone nom="retour" className="size-6 text-on-ink" />
        </Link>
        <div className="mt-4 flex items-center gap-3">
          <span className="flex size-[52px] items-center justify-center rounded-cta bg-primary">
            <Icone nom="cadenas" className="size-6 text-text" />
          </span>
          <div>
            <h1 className="text-ecran leading-tight font-extrabold">Confidentialité</h1>
            <p className="text-corps font-medium text-on-ink-muted">Vos données, vos choix</p>
          </div>
        </div>
      </header>
      <main className="flex flex-col gap-4 px-6 py-5">
        <Carte titre="Vos données">
          <LigneInfo icone="donnees" titre="Ce que nous collectons" sousTitre="Compte, entreprise, clients, devis, audios" />
          <LigneInfo icone="cible" titre="Pourquoi" sousTitre="Créer, envoyer et suivre vos devis" />
          <LigneInfo icone="repere" titre="Où elles sont hébergées" sousTitre="En France, dans l’Union européenne" />
        </Carte>
        <Carte titre="IA et conservation">
          <LigneInfo icone="processeur" titre="Transcription et extraction" sousTitre="Prestataires IA hébergés dans l’UE" />
          <LigneInfo icone="interdit" titre="Aucun entraînement" sousTitre="Vos données n’entraînent pas l’IA" />
          <LigneInfo icone="horloge" titre="Audios et transcriptions" sousTitre="Effacés automatiquement sous 7 jours" />
          <LigneInfo icone="document" titre="Devis envoyés" sousTitre="Conservés selon vos obligations légales" />
        </Carte>
        <Carte titre="Vos choix">
          {consentements.isPending && <Chargement libelle="Chargement de vos choix…" />}
          {consentements.isError && <EchecChargement message={consentements.error.message} onReessayer={() => void consentements.refetch()} />}
          <LigneInfo
            icone="micro"
            titre="Dictée vocale"
            sousTitre={
              consentements.isPending ? '…' : consentements.isError ? 'Indisponible' : dictee ? `Acceptée le ${dateFr(dictee.accepte_le)} · version ${dictee.version_document}` : 'Non autorisée'
            }
            droite={dictee ? <Badge ton="succes">Active</Badge> : consentements.data && <Link to="/consentement-dictee" className="flex h-12 items-center text-corps font-bold text-accent">Autoriser</Link>}
          />
          {dictee && (
            <p className="flex items-center gap-2 pl-12 text-meta text-secondary">
              Retirer mon consentement <BadgeBientot />
            </p>
          )}
          <LigneInfo
            icone="documentValide"
            titre="Documents acceptés"
            sousTitre={cgu && politique ? `CGU ${cgu.version_document} et confidentialité ${politique.version_document}` : '—'}
          />
          <LigneInfo icone="export" titre="Exporter mes données" sousTitre="Clients, devis et catalogue" droite={<BadgeBientot />} />
          <LigneInfo icone="corbeille" danger titre="Supprimer mon compte" sousTitre="Clôture et anonymisation" droite={<BadgeBientot />} />
        </Carte>
        <p className="text-meta text-secondary">Rudder · version 1.0</p>
      </main>
    </div>
  )
}
