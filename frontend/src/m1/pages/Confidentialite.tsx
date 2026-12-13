import { useState } from 'react'
import { Link, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useSession } from '../../auth/contexte'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { FenetreFlottante } from '../../ui/FenetreFlottante'
import { Icone } from '../../ui/Icone'
import { LigneInfo } from '../../ui/LigneInfo'
import {
  consentementActif,
  useCloturerCompte,
  useConsentements,
  useExporterDonnees,
  useModifierPreferences,
  useMoi,
  useRetirerDictee,
} from '../requetes'

const dateFr = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { timeZone: 'Europe/Paris' })

/**
 * Retrait du consentement à la dictée (RGPD art. 7.3) : aussi simple que de le donner, avec
 * une confirmation. Les devis existants ne changent pas ; la dictée peut être réautorisée.
 */
function RetraitDictee({ onRetire }: { onRetire: () => void }) {
  const retirer = useRetirerDictee()
  const [confirmer, setConfirmer] = useState(false)
  if (!confirmer) {
    return (
      <button type="button" onClick={() => setConfirmer(true)} className="flex h-12 items-center pl-12 text-left text-corps font-bold text-accent focus-visible:outline-2 focus-visible:outline-border-focus">
        Retirer mon consentement
      </button>
    )
  }
  return (
    <section role="alertdialog" aria-label="Retirer mon consentement" className="flex flex-col gap-3 rounded-card border-[1.5px] border-border-control bg-surface p-4">
      <p className="text-corps font-semibold">Retirer votre consentement à la dictée ? Vous ne pourrez plus dicter de devis tant que vous ne l’aurez pas redonné. Vos devis existants ne changent pas.</p>
      {retirer.error && <Alerte ton="erreur">{retirer.error.message}</Alerte>}
      <div className="flex gap-3">
        <Bouton variante="secondaire" onClick={() => setConfirmer(false)}>
          Annuler
        </Bouton>
        <Bouton className="flex-1" enCours={retirer.isPending} onClick={() => retirer.mutate(undefined, { onSuccess: onRetire })}>
          Retirer
        </Bouton>
      </div>
    </section>
  )
}

/**
 * E29 — Confidentialité et données (US-43). Contenu informatif provisoire, à faire valider
 * par un professionnel avant production (RG_07). Retrait du consentement à la dictée actif
 * (art. 7.3) ; export et suppression du compte : « Bientôt » (US-46).
 */
function InterrupteurNotifications() {
  const moi = useMoi()
  const modifier = useModifierPreferences()
  const actif = moi.data?.utilisateur.notifications_email_actives
  if (actif === undefined) return null
  return (
    <div className="flex flex-col gap-2">
      <LigneInfo
        icone="cloche"
        titre="Notifications par e-mail"
        sousTitre="Être prévenu quand une dictée est prête ou en erreur"
        droite={
          <button
            type="button"
            role="switch"
            aria-checked={actif}
            aria-label="Notifications par e-mail"
            disabled={modifier.isPending}
            onClick={() => modifier.mutate({ notifications_email_actives: !actif })}
            className={`relative flex h-12 w-14 shrink-0 items-center rounded-pill px-1 transition-colors focus-visible:outline-2 focus-visible:outline-border-focus ${
              actif ? 'bg-primary' : 'bg-border-control'
            }`}
          >
            <span
              className={`size-6 rounded-full bg-surface shadow-xs transition-transform ${
                actif ? 'translate-x-6' : 'translate-x-0'
              }`}
            />
          </button>
        }
      />
      {modifier.isError && <Alerte ton="erreur">Impossible d’enregistrer votre préférence.</Alerte>}
    </div>
  )
}

function ActionExportDonnees() {
  const exporter = useExporterDonnees()
  const [telecharge, setTelecharge] = useState(false)

  const lancer = () => {
    setTelecharge(false)
    exporter.mutate(undefined, {
      onSuccess: (blob) => {
        const url = URL.createObjectURL(blob)
        const a = document.createElement('a')
        a.href = url
        a.download = `export-rudder-${new Date().toISOString().slice(0, 10)}.zip`
        document.body.appendChild(a)
        a.click()
        a.remove()
        URL.revokeObjectURL(url)
        setTelecharge(true)
      },
    })
  }

  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        disabled={exporter.isPending}
        onClick={lancer}
        className="flex min-h-14 w-full items-center gap-3 rounded-field border border-border-control bg-surface px-3 py-2 text-left focus-visible:outline-2 focus-visible:outline-border-focus"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
          <Icone nom="export" className="size-5 text-accent" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-corps font-bold text-text">
            {exporter.isPending ? 'Préparation de l’archive…' : 'Exporter mes données'}
          </span>
          <span className="block text-meta text-secondary">Archive ZIP : clients, devis et catalogue</span>
        </span>
        <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
      </button>
      {telecharge && <Alerte ton="succes">Archive téléchargée (JSON et CSV).</Alerte>}
      {exporter.isError && <Alerte ton="erreur">{exporter.error.message}</Alerte>}
    </div>
  )
}

function ActionSuppressionCompte() {
  const [ouvert, setOuvert] = useState(false)
  const [motDePasse, setMotDePasse] = useState('')
  const [confirmation, setConfirmation] = useState('')
  const cloturer = useCloturerCompte()
  const { deconnecter } = useSession()
  const navigate = useNavigate()

  const pret = motDePasse.length > 0 && confirmation.trim().toUpperCase() === 'SUPPRIMER'

  const soumettre = () => {
    if (!pret) return
    cloturer.mutate(
      { mot_de_passe: motDePasse, confirmation: 'SUPPRIMER' },
      {
        onSuccess: async () => {
          setOuvert(false)
          await deconnecter()
          void navigate('/connexion', { replace: true })
        },
      },
    )
  }

  return (
    <>
      <button
        type="button"
        onClick={() => {
          cloturer.reset()
          setMotDePasse('')
          setConfirmation('')
          setOuvert(true)
        }}
        className="flex min-h-14 w-full items-center gap-3 rounded-field border border-error/30 bg-surface px-3 py-2 text-left focus-visible:outline-2 focus-visible:outline-border-focus"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-error-bg">
          <Icone nom="corbeille" className="size-5 text-error" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-corps font-bold text-error">Supprimer mon compte</span>
          <span className="block text-meta text-secondary">Clôture et anonymisation irréversible</span>
        </span>
        <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
      </button>

      {ouvert && (
        <FenetreFlottante titre="Supprimer mon compte" onFermer={() => setOuvert(false)}>
          <div className="flex flex-col gap-4">
            <Alerte ton="alerte">
              Cette action est irréversible : votre compte est anonymisé, vos brouillons, logos et audios sont supprimés. Les devis déjà validés ou envoyés restent conservés selon les obligations comptables légales (10 ans).
            </Alerte>
            <ChampTexte
              libelle="Mot de passe actuel"
              type="password"
              autoComplete="current-password"
              value={motDePasse}
              onChange={(e) => setMotDePasse(e.target.value)}
            />
            <ChampTexte
              libelle="Tapez SUPPRIMER pour confirmer"
              placeholder="SUPPRIMER"
              value={confirmation}
              onChange={(e) => setConfirmation(e.target.value)}
            />
            {cloturer.isError && <Alerte ton="erreur">{messageErreur(cloturer.error.erreur, 'Impossible de clôturer ce compte.')}</Alerte>}
            <div className="flex gap-3">
              <Bouton variante="secondaire" onClick={() => setOuvert(false)}>
                Annuler
              </Bouton>
              <Bouton className="flex-1" disabled={!pret} enCours={cloturer.isPending} onClick={soumettre}>
                Clôturer définitivement
              </Bouton>
            </div>
          </div>
        </FenetreFlottante>
      )}
    </>
  )
}

export function Confidentialite() {
  const consentements = useConsentements()
  const [retire, setRetire] = useState(false)
  const dictee = consentementActif(consentements.data, 'TRAITEMENT_VOCAL_IA')
  // Liste triée du plus récent au plus ancien : le dernier choix de l'utilisateur.
  const derniereDictee = consentements.data?.find((c) => c.type_consentement === 'TRAITEMENT_VOCAL_IA')
  const cgu = consentementActif(consentements.data, 'CGU')
  const politique = consentementActif(consentements.data, 'POLITIQUE_CONFIDENTIALITE')

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <header className="bg-ink px-6 pt-[max(3rem,calc(env(safe-area-inset-top)+1rem))] pb-6 text-on-ink">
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
              consentements.isPending
                ? '…'
                : consentements.isError
                  ? 'Indisponible'
                  : dictee
                    ? `Acceptée le ${dateFr(dictee.accepte_le)} · version ${dictee.version_document}`
                    : derniereDictee?.revoque_le
                      ? `Retirée le ${dateFr(derniereDictee.revoque_le)}`
                      : 'Non autorisée'
            }
            droite={dictee ? <Badge ton="succes">Active</Badge> : consentements.data && <Link to="/consentement-dictee" className="flex h-12 items-center text-corps font-bold text-accent">Autoriser</Link>}
          />
          {dictee && <RetraitDictee onRetire={() => setRetire(true)} />}
          {retire && !dictee && <Alerte ton="succes">Consentement retiré : la dictée est désactivée.</Alerte>}
          {consentements.isSuccess && <InterrupteurNotifications />}
          <LigneInfo
            icone="documentValide"
            titre="Documents acceptés"
            sousTitre={cgu && politique ? `CGU ${cgu.version_document} et confidentialité ${politique.version_document}` : '—'}
          />
          <ActionExportDonnees />
          <ActionSuppressionCompte />
        </Carte>
        <p className="text-meta text-secondary">Rudder · version 1.0</p>
      </main>
    </div>
  )
}
