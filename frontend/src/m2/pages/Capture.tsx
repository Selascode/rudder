import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Link, useNavigate } from 'react-router'
import { z } from 'zod'
import { Alerte } from '../../ui/Alerte'
import { Bouton } from '../../ui/Bouton'
import { cx } from '../../ui/classes'
import { Carte } from '../../ui/Carte'
import { EnTeteEcran } from '../../ui/EnTeteEcran'
import { Icone } from '../../ui/Icone'
import { LigneInfo } from '../../ui/LigneInfo'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { Antiseche } from '../Antiseche'
import { EtapesTraitement, etapesDe } from '../composants'
import { type Enregistrement, minutage, useEnregistreur } from '../enregistreur'
import { ajouterCapture, type Capture as CaptureLocale, demandeEnvoyee, remettreEnAttente, supprimerCapture, synchroniser, useCaptures } from '../file'

type Mode = 'VOCAL' | 'ECRIT'

/** Saisie écrite (E09) : même limite que l'API (`TEXTE_MAX_CARACTERES`). */
export const TEXTE_MAX = 2000

const schemaTexte = z.object({
  texte: z.string().trim().min(1, 'Décrivez les travaux à chiffrer.').max(TEXTE_MAX, `${TEXTE_MAX.toLocaleString('fr-FR')} caractères au plus.`),
})
type ValeursTexte = z.infer<typeof schemaTexte>

/** Pastille « Brouillon » de l'en-tête (E08, E09). */
function PastilleBrouillon() {
  return (
    <span className="flex h-8 items-center gap-1.5 rounded-pill bg-on-ink-surface px-3 text-meta font-semibold text-on-ink">
      <span aria-hidden="true" className="size-1.5 rounded-full bg-primary" />
      Brouillon
    </span>
  )
}

function Onglets({ mode, onChange }: { mode: Mode; onChange: (m: Mode) => void }) {
  const onglets: Array<{ valeur: Mode; libelle: string; icone: 'micro' | 'clavier' }> = [
    { valeur: 'VOCAL', libelle: 'Vocal', icone: 'micro' },
    { valeur: 'ECRIT', libelle: 'Écrit (clavier)', icone: 'clavier' },
  ]
  return (
    <div role="radiogroup" aria-label="Mode de saisie" className="grid grid-cols-2 gap-1 rounded-card border border-border bg-surface p-1 shadow-[0_2px_8px_rgb(23_36_58/0.04)]">
      {onglets.map((o) => (
        <button
          key={o.valeur}
          type="button"
          role="radio"
          aria-checked={mode === o.valeur}
          onClick={() => onChange(o.valeur)}
          className={cx(
            'flex h-12 items-center justify-center gap-2 rounded-cta text-corps font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
            mode === o.valeur ? 'bg-ink text-on-ink' : 'text-secondary',
          )}
        >
          <Icone nom={o.icone} className={cx('size-5', mode === o.valeur ? 'text-on-ink' : 'text-secondary')} />
          {o.libelle}
        </button>
      ))}
    </div>
  )
}

/** Bouton d'action secondaire de E08 (Pause, Réécouter, Recommencer) : 64 px, icône au-dessus. */
function ActionCapture({ icone, libelle, onClick, disabled }: { icone: 'pause' | 'lecture' | 'recommencer' | 'micro'; libelle: string; onClick: () => void; disabled?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      className="flex h-16 flex-col items-center justify-center gap-1 rounded-cta border-[1.5px] border-border-control bg-surface text-libelle font-bold text-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus disabled:cursor-not-allowed disabled:opacity-50"
    >
      <Icone nom={icone} className="size-5 text-text" />
      {libelle}
    </button>
  )
}

/** Lecture de l'enregistrement avant envoi (« Réécouter »). */
function useLecture(audio: Blob | undefined) {
  const [element, setElement] = useState<HTMLAudioElement | null>(null)
  const [enLecture, setEnLecture] = useState(false)
  useEffect(() => {
    if (!audio) return
    const url = URL.createObjectURL(audio)
    const lecteur = new Audio(url)
    lecteur.onended = () => setEnLecture(false)
    setElement(lecteur)
    return () => {
      lecteur.pause()
      URL.revokeObjectURL(url)
      setElement(null)
      setEnLecture(false)
    }
  }, [audio])
  const basculer = () => {
    if (!element) return
    if (enLecture) {
      element.pause()
      setEnLecture(false)
    } else {
      // eslint-disable-next-line react-hooks/immutability -- lecteur audio du navigateur, pas un état React
      element.currentTime = 0
      void element.play().then(() => setEnLecture(true)).catch(() => setEnLecture(false))
    }
  }
  return { enLecture, basculer }
}

function PanneauVocal({ onTerminer, onEcrit }: { onTerminer: (e: Enregistrement) => void; onEcrit: () => void }) {
  const enr = useEnregistreur()
  const lecture = useLecture(enr.resultat?.audio)
  const actif = enr.etat === 'enregistrement' || enr.etat === 'pause'

  if (enr.etat === 'erreur') {
    return (
      <div className="flex flex-col gap-3">
        <Alerte ton="erreur">{enr.erreur}</Alerte>
        <Bouton variante="secondaire" onClick={onEcrit}>
          Passer à l’écrit
        </Bouton>
        <Bouton variante="secondaire" onClick={() => void enr.demarrer()}>
          Réessayer le micro
        </Bouton>
      </div>
    )
  }

  const terminer = () => (enr.etat === 'termine' && enr.resultat ? onTerminer(enr.resultat) : enr.arreter(onTerminer))
  const enCours = enr.etat === 'enregistrement'

  return (
    <div className="flex flex-col items-center gap-5">
      <div className="relative flex size-56 items-center justify-center">
        {enCours && (
          <>
            <span
              aria-hidden="true"
              data-testid="onde-enregistrement-1"
              className="pointer-events-none absolute inset-0 rounded-full border-4 border-primary/50 bg-primary/10 motion-safe:animate-onde-micro"
            />
            <span
              aria-hidden="true"
              data-testid="onde-enregistrement-2"
              style={{ animationDelay: '600ms' }}
              className="pointer-events-none absolute inset-0 rounded-full border-2 border-primary/40 motion-safe:animate-onde-micro"
            />
          </>
        )}
        <span
          aria-hidden="true"
          className={cx(
            'absolute inset-2 rounded-full transition-all duration-300',
            enCours
              ? 'border-[8px] border-primary/35 shadow-[0_0_28px_rgb(67_191_162/0.35)]'
              : actif || enr.etat === 'termine'
                ? 'border-[10px] border-primary/25'
                : 'bg-primary/15',
          )}
        />
        <button
          type="button"
          data-animation={enCours ? 'active' : 'arret'}
          onClick={() => (actif ? enr.arreter() : enr.etat === 'repos' ? void enr.demarrer() : undefined)}
          disabled={enr.etat === 'demarrage' || enr.etat === 'termine'}
          aria-label={actif ? 'Arrêter l’enregistrement' : 'Démarrer l’enregistrement'}
          className={cx(
            'relative flex size-40 items-center justify-center rounded-full transition-transform duration-200 focus-visible:outline-2 focus-visible:outline-offset-4 focus-visible:outline-border-focus disabled:cursor-default',
            enCours
              ? 'border-4 border-primary bg-ink shadow-[0_0_0_8px_rgb(67_191_162/0.2)]'
              : actif || enr.etat === 'termine'
                ? 'border-4 border-primary bg-ink'
                : 'bg-primary shadow-[0_8px_20px_rgb(67_191_162/0.4)] hover:scale-[1.03] active:scale-[0.98]',
          )}
        >
          <Icone
            nom="micro"
            className={cx(
              'size-14 transition-transform',
              actif || enr.etat === 'termine' ? 'text-primary' : 'text-surface',
              enCours && 'motion-safe:animate-micro-actif',
            )}
          />
          {enCours && (
            <span
              aria-hidden="true"
              className="absolute top-3 right-5 size-3.5 rounded-full border-2 border-surface bg-error motion-safe:animate-point-rec"
            />
          )}
        </button>
      </div>

      {enr.etat === 'repos' || enr.etat === 'demarrage' ? (
        <div className="text-center">
          <p className="text-section font-bold">{enr.etat === 'demarrage' ? 'Ouverture du micro…' : 'Appuyez pour parler'}</p>
          <p className="text-corps font-medium text-secondary">Client, travaux, quantités et remarques</p>
        </div>
      ) : (
        <>
          <p className="flex items-center gap-2" role="status">
            {enCours && <span aria-hidden="true" className="size-2.5 rounded-full bg-error motion-safe:animate-point-rec" />}
            <span className="text-carte font-extrabold tabular-nums" aria-hidden="true">
              {minutage(enr.secondes)}
            </span>
            <span className="text-corps font-medium text-secondary">
              {enCours ? 'Enregistrement en cours' : enr.etat === 'pause' ? 'En pause' : 'Enregistrement terminé'}
              <span className="sr-only"> ({minutage(enr.secondes)})</span>
            </span>
          </p>
          {enr.niveaux.length > 0 && (
            <div aria-hidden="true" className="flex h-8 items-center gap-[3px]">
              {enr.niveaux.map((n, i) => (
                <span key={i} className="w-[3px] rounded-full bg-primary transition-[height] duration-100" style={{ height: `${Math.max(4, n * 32)}px` }} />
              ))}
            </div>
          )}
          <Antiseche etat={enr.etat} />
          <div className="grid w-full grid-cols-3 gap-2">
            <ActionCapture icone={enr.etat === 'pause' ? 'micro' : 'pause'} libelle={enr.etat === 'pause' ? 'Reprendre' : 'Pause'} onClick={enr.basculerPause} disabled={!actif} />
            <ActionCapture icone="lecture" libelle={lecture.enLecture ? 'Arrêter' : 'Réécouter'} onClick={lecture.basculer} disabled={enr.etat !== 'termine'} />
            <ActionCapture icone="recommencer" libelle="Recommencer" onClick={enr.recommencer} />
          </div>
          <Bouton pleineLargeur onClick={terminer}>
            <Icone nom="coche" className="size-5 text-text" />
            Terminer et analyser
          </Bouton>
        </>
      )}
    </div>
  )
}

function PanneauEcrit({ onEnregistrer }: { onEnregistrer: (texte: string) => Promise<void> }) {
  const { register, handleSubmit, watch, formState } = useForm<ValeursTexte>({ resolver: zodResolver(schemaTexte), defaultValues: { texte: '' } })
  const longueur = watch('texte').length
  return (
    <form noValidate onSubmit={(e) => void handleSubmit(({ texte }) => onEnregistrer(texte))(e)} className="flex flex-col gap-4">
      <div className="flex flex-col gap-1">
        <ZoneTexte
          libelle="Description des travaux"
          rows={8}
          maxLength={TEXTE_MAX}
          placeholder="Ex. : salle de bain chez M. Martin à Lyon 3e, dépose de la baignoire, 12 m² de carrelage au sol…"
          erreur={formState.errors.texte?.message}
          {...register('texte')}
        />
        <p className="text-right text-meta font-medium text-secondary">
          {longueur.toLocaleString('fr-FR')} / {TEXTE_MAX.toLocaleString('fr-FR')}
        </p>
      </div>
      <Bouton type="submit" pleineLargeur enCours={formState.isSubmitting}>
        <Icone nom="coche" className="size-5 text-text" />
        Enregistrer
      </Bouton>
    </form>
  )
}

/** Dictée confiée à la file mais pas encore reçue par le serveur (E08 « En attente d'envoi »). */
function SuiviLocal({ capture, envoiEnCours, onEnvoyer, onNouvelle }: { capture: CaptureLocale; envoiEnCours: boolean; onEnvoyer: () => void; onNouvelle: () => void }) {
  return (
    <div className="flex flex-col gap-5">
      {capture.etat === 'attente' ? (
        <div role="status" className="flex items-center gap-3 rounded-card border border-warning/40 bg-warning-bg p-4">
          <span className="flex size-10 shrink-0 items-center justify-center rounded-field bg-surface">
            <Icone nom="hors-ligne" className="size-5 text-warning" />
          </span>
          <div className="min-w-0 flex-1">
            <p className="text-corps font-bold text-text">En attente d’envoi</p>
            <p className="text-meta font-medium text-warning-text">Sauvegardé sur le téléphone, envoyé dès le retour du réseau</p>
          </div>
          <button
            type="button"
            onClick={onEnvoyer}
            disabled={envoiEnCours}
            className="h-12 shrink-0 rounded-field bg-ink px-4 text-corps font-bold text-on-ink focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus disabled:opacity-60"
          >
            {envoiEnCours ? 'Envoi…' : 'Réessayer'}
          </button>
        </div>
      ) : (
        <div className="flex flex-col gap-3">
          <Alerte ton="erreur">{capture.message}</Alerte>
          {capture.statut_refus === 403 && (
            <Link to="/consentement-dictee" className="flex h-12 items-center text-corps font-bold text-accent">
              Revoir mon consentement à la dictée
            </Link>
          )}
          <Bouton variante="secondaire" onClick={() => void remettreEnAttente(capture.cle).then(onEnvoyer)}>
            Renvoyer
          </Bouton>
          <Bouton variante="secondaire" onClick={() => void supprimerCapture(capture.cle).then(onNouvelle)}>
            Supprimer cette dictée
          </Bouton>
        </div>
      )}
      <EtapesTraitement etapes={etapesDe({ local: true })} />
      <Bouton variante="secondaire" onClick={onNouvelle}>
        Nouvelle dictée
      </Bouton>
    </div>
  )
}

/**
 * E08 (capture vocale) et E09 (saisie de texte), US-08 à US-10. La dictée est d'abord écrite
 * sur le téléphone, puis envoyée : reçue, l'écran passe au suivi ; sans réseau, elle attend
 * et part toute seule au retour du réseau (DEC-040).
 */
export function Capture() {
  const [mode, setMode] = useState<Mode>('VOCAL')
  const [cle, setCle] = useState<string | null>(null)
  const [envoiEnCours, setEnvoiEnCours] = useState(false)
  const captures = useCaptures()
  const navigate = useNavigate()
  const capture = cle ? captures?.find((c) => c.cle === cle) : undefined

  const suivre = (id: string) => navigate(`/devis/dictees/${id}`, { replace: true })

  const envoyer = async (aEnvoyer: string) => {
    setEnvoiEnCours(true)
    try {
      const demande = (await synchroniser()).get(aEnvoyer) ?? demandeEnvoyee(aEnvoyer)
      if (demande) void suivre(demande.id)
    } finally {
      setEnvoiEnCours(false)
    }
  }

  const confier = async (donnees: Parameters<typeof ajouterCapture>[0]) => {
    const nouvelle = await ajouterCapture(donnees)
    setCle(nouvelle)
    await envoyer(nouvelle)
  }

  // Envoyée par la synchronisation automatique (retour du réseau) pendant que l'écran est ouvert.
  const envoyeeEntreTemps = cle !== null && captures !== undefined && capture === undefined ? demandeEnvoyee(cle) : undefined
  useEffect(() => {
    if (envoyeeEntreTemps) void navigate(`/devis/dictees/${envoyeeEntreTemps.id}`, { replace: true })
  }, [envoyeeEntreTemps, navigate])

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre={mode === 'VOCAL' ? 'Capture vocale' : 'Saisie de texte'}
        sousTitre={mode === 'VOCAL' ? 'Décrivez le chantier, Rudder rédige le devis' : 'Écrivez librement, Rudder structure le devis'}
        retour="/devis"
        action={<PastilleBrouillon />}
      />
      <main className="flex flex-col gap-5 px-6 pt-5 pb-10">
        {capture ? (
          <div className="lg:mx-auto lg:w-full lg:max-w-2xl">
            <SuiviLocal capture={capture} envoiEnCours={envoiEnCours} onEnvoyer={() => void envoyer(capture.cle)} onNouvelle={() => setCle(null)} />
          </div>
        ) : (
          <div className="flex flex-col gap-5 lg:grid lg:grid-cols-[1.25fr_0.75fr] lg:items-start lg:gap-6">
            <div className="flex flex-col gap-5">
              <Onglets mode={mode} onChange={setMode} />
              {mode === 'VOCAL' ? (
                <PanneauVocal onTerminer={(e) => void confier({ type_source: 'VOCAL', audio: e.audio, duree_secondes: e.duree_secondes })} onEcrit={() => setMode('ECRIT')} />
              ) : (
                <PanneauEcrit onEnregistrer={(texte) => confier({ type_source: 'ECRIT', texte })} />
              )}
              <Link to="/devis/catalogue" className="block rounded-cta focus-visible:outline-2 focus-visible:outline-border-focus">
                <LigneInfo encadree icone="liste" titre="Créer depuis mon catalogue" sousTitre="Ligne par ligne, sans dictée" droite={<Icone nom="chevron" className="size-5 text-secondary" />} />
              </Link>
            </div>

            <aside aria-label="Guide de dictée sur ordinateur" className="hidden flex-col gap-4 lg:flex">
              <Carte titre="Espace de rédaction ordinateur">
                <p className="text-corps leading-relaxed text-secondary">
                  {mode === 'VOCAL'
                    ? 'Utilisez le microphone de votre ordinateur ou passez à l’onglet Écrit pour coller directement un email ou un message client.'
                    : 'Collez un email, un SMS ou vos notes de métré : l’IA extrait le client, les postes et les quantités de votre catalogue.'}
                </p>
                <ul className="flex flex-col gap-2 text-meta text-secondary">
                  <li className="rounded-field bg-bg px-3 py-2">
                    <strong className="text-text">Client & adresse :</strong> nom, commune ou chantier
                  </li>
                  <li className="rounded-field bg-bg px-3 py-2">
                    <strong className="text-text">Postes & quantités :</strong> surfaces en m², unités, forfaits
                  </li>
                  <li className="rounded-field bg-bg px-3 py-2">
                    <strong className="text-text">Précisions :</strong> accès, contraintes, remise souhaitée
                  </li>
                </ul>
                <Link to="/devis/dictees" className="text-corps font-bold text-accent hover:underline">
                  Voir l’historique des dictées →
                </Link>
              </Carte>
            </aside>
          </div>
        )}
      </main>
    </div>
  )
}
