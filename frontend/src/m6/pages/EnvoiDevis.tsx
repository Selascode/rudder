import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useMemo, useRef, useState } from 'react'
import { useForm } from 'react-hook-form'
import { Navigate, useNavigate } from 'react-router'
import { z } from 'zod'
import { type EchecApi, placerErreurs } from '../../api/erreurs'
import { EnTeteDevis, GabaritDevis } from '../../m5/pages/commun'
import { dateCourte, type Devis } from '../../m5/devis'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { ChampTexte } from '../../ui/ChampTexte'
import { cx } from '../../ui/classes'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone, type NomIcone } from '../../ui/Icone'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { estEnvoyable } from '../envoi'
import { copierTexte, partagerFichier, peutPartagerFichier, telechargerFichier } from '../partage'
import { type Envoi, type EnvoiPrerempli, useEnvoiPrerempli, useEnvoyerDevis, usePdfDevis } from '../requetes'

const schemaEmail = z.object({
  destinataire: z.string().trim().pipe(z.email({ error: 'Saisissez l’adresse email du client.' })),
  objet: z.string().trim().min(1, 'Indiquez l’objet de l’email.').max(200, 'Objet limité à 200 caractères.'),
  message: z.string().trim().min(1, 'Écrivez un message au client.').max(5000, 'Message limité à 5 000 caractères.'),
})
type ValeursEmail = z.infer<typeof schemaEmail>

type Issue = { canal: 'EMAIL'; envoi: Envoi } | { canal: 'LIEN_PARTAGE'; envoi: Envoi; copie: boolean } | { canal: 'MANUEL'; envoi: Envoi; partage: boolean }
type Demande = 'lien' | 'partage' | 'telechargement'

const CONFIRMATIONS: Record<Demande, { message: string; libelle: string }> = {
  lien: {
    message: 'Créer un lien vers le devis ? Le client pourra le lire, le signer ou le refuser, sans compte. Le devis sera marqué « Envoyé ».',
    libelle: 'Créer le lien',
  },
  partage: {
    message: 'Partager le PDF depuis votre téléphone ? Une fois le partage fait, le devis sera marqué « Envoyé ».',
    libelle: 'Partager',
  },
  telechargement: {
    message: 'Télécharger le PDF pour le transmettre vous-même au client ? Le devis sera marqué « Envoyé ».',
    libelle: 'Télécharger',
  },
}

/** Second geste avant un envoi hors email : rien n'est tracé sans lui (RG_01). */
function ConfirmationEnvoi({ demande, enCours, onConfirmer, onAnnuler }: { demande: Demande; enCours: boolean; onConfirmer: () => void; onAnnuler: () => void }) {
  const { message, libelle } = CONFIRMATIONS[demande]
  const confirmer = useRef<HTMLButtonElement>(null)
  // Sous le formulaire, la question serait cachée par la barre du bas : on l'amène au centre
  // et le focus va au bouton de confirmation (clavier, lecteur d'écran).
  useEffect(() => {
    confirmer.current?.scrollIntoView?.({ block: 'center', behavior: 'smooth' })
    confirmer.current?.focus({ preventScroll: true })
  }, [demande])
  return (
    <section role="alertdialog" aria-label={libelle} className="flex flex-col gap-3 rounded-card border-[1.5px] border-primary bg-surface p-5">
      <p className="text-corps font-semibold">{message}</p>
      <div className="flex gap-3">
        <Bouton variante="secondaire" onClick={onAnnuler}>
          Annuler
        </Bouton>
        <Bouton ref={confirmer} className="flex-1" enCours={enCours} onClick={onConfirmer}>
          {libelle}
        </Bouton>
      </div>
    </section>
  )
}

function BoutonSecondaire({ icone, children, disabled, onClick }: { icone: NomIcone; children: string; disabled?: boolean; onClick: () => void }) {
  return (
    <button
      type="button"
      disabled={disabled}
      onClick={onClick}
      className={cx(
        'inline-flex h-12 flex-1 items-center justify-center gap-2 rounded-cta border-[1.5px] border-text bg-surface px-3 text-corps font-bold text-text',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus disabled:cursor-not-allowed disabled:opacity-50',
      )}
    >
      <Icone nom={icone} className="size-5 text-text" />
      {children}
    </button>
  )
}

/** Carte du fichier joint : nom et total TTC du serveur ; coche quand le PDF figé est prêt. */
function CarteFichier({ devis, nom }: { devis: Devis; nom: string }) {
  const pdf = usePdfDevis(devis.id)
  return (
    <section aria-label="Pièce jointe" className="flex items-center gap-3 rounded-card border border-border bg-surface p-4">
      <span className="flex size-11 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
        <Icone nom="document" className="size-5 text-accent" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block truncate text-corps font-bold">{nom}</span>
        <span className="block text-meta text-secondary">
          {formaterEuros(devis.total_ttc)} TTC
          {pdf.isPending && ' · préparation du PDF…'}
        </span>
        {pdf.isError && <span className="block text-meta font-semibold text-error">{pdf.error.message}</span>}
      </span>
      {pdf.data && (
        <span role="img" aria-label="PDF prêt">
          <Icone nom="coche" className="size-6 text-success" />
        </span>
      )}
    </section>
  )
}

/** Après l'envoi : ce qui est parti, et le lien à copier (second geste si la copie a été refusée). */
function Resultat({ issue, onCopie }: { issue: Issue; onCopie: () => void }) {
  const jusquAu = dateCourte(issue.envoi.lien_expire_le)
  if (issue.canal === 'EMAIL') {
    return (
      <Alerte ton="succes">
        Devis envoyé à {issue.envoi.destinataire}. Le client peut aussi le consulter en ligne jusqu’au {jusquAu}.
      </Alerte>
    )
  }
  if (issue.canal === 'MANUEL') {
    return <Alerte ton="succes">{issue.partage ? 'PDF partagé' : 'PDF téléchargé'} : le devis est marqué envoyé.</Alerte>
  }
  return (
    <section aria-label="Lien du devis" className="flex flex-col gap-3 rounded-card border border-border bg-surface p-5">
      <Alerte ton="succes">{issue.copie ? 'Lien copié' : 'Lien créé'} : le devis est marqué envoyé.</Alerte>
      <ChampTexte libelle="Lien de consultation" value={issue.envoi.lien} readOnly onFocus={(e) => e.currentTarget.select()} aide={`Valable jusqu’au ${jusquAu}. Le client y lit le devis et peut le signer, sans compte.`} />
      <Bouton variante="secondaire" onClick={onCopie}>
        <Icone nom="copie" className="size-5 text-text" />
        {issue.copie ? 'Copier à nouveau' : 'Copier le lien'}
      </Bouton>
    </section>
  )
}

function Formulaire({ devis, prerempli }: { devis: Devis; prerempli: EnvoiPrerempli }) {
  const navigate = useNavigate()
  const pdf = usePdfDevis(devis.id)
  const envoyer = useEnvoyerDevis(devis.id)
  const [demande, setDemande] = useState<Demande | null>(null)
  const [issue, setIssue] = useState<Issue | null>(null)
  const [erreur, setErreur] = useState<string | null>(null)
  const [note, setNote] = useState<string | null>(null)
  const { register, handleSubmit, setError, formState } = useForm<ValeursEmail>({
    resolver: zodResolver(schemaEmail),
    defaultValues: { destinataire: prerempli.destinataire ?? '', objet: prerempli.objet, message: prerempli.message },
  })
  const e = formState.errors
  const fichier = useMemo(() => (pdf.data ? new File([pdf.data], prerempli.nom_fichier, { type: 'application/pdf' }) : null), [pdf.data, prerempli.nom_fichier])

  const echouer = (echec: EchecApi) => {
    setDemande(null)
    setErreur(placerErreurs(echec, ['destinataire', 'objet', 'message'], setError))
  }
  const reinitialiser = () => {
    setErreur(null)
    setNote(null)
  }

  const parEmail = (v: ValeursEmail) => {
    reinitialiser()
    envoyer.mutate({ canal: 'EMAIL', ...v }, { onSuccess: (envoi) => setIssue({ canal: 'EMAIL', envoi }), onError: echouer })
  }

  const creerLien = () => {
    envoyer.mutate(
      { canal: 'LIEN_PARTAGE' },
      {
        onSuccess: async (envoi) => {
          setDemande(null)
          setIssue({ canal: 'LIEN_PARTAGE', envoi, copie: await copierTexte(envoi.lien) })
        },
        onError: echouer,
      },
    )
  }

  // Appelé dans le geste « Partager » : la feuille de partage s'ouvre avant tout appel réseau.
  const partagerOuTelecharger = async () => {
    if (!fichier) return
    const partage = demande === 'partage'
    if (partage) {
      try {
        if ((await partagerFichier(fichier, `Devis ${devis.numero ?? ''}`.trim())) === 'annule') {
          setDemande(null)
          setNote('Partage annulé : le devis n’est pas marqué envoyé.')
          return
        }
      } catch {
        setDemande(null)
        setErreur('Le partage a échoué. Réessayez, ou envoyez le devis par e-mail.')
        return
      }
    } else {
      telechargerFichier(fichier)
    }
    envoyer.mutate(
      { canal: 'MANUEL' },
      {
        onSuccess: (envoi) => {
          setDemande(null)
          setIssue({ canal: 'MANUEL', envoi, partage })
        },
        onError: echouer,
      },
    )
  }

  const copierDeNouveau = async () => {
    if (issue?.canal !== 'LIEN_PARTAGE') return
    const copie = await copierTexte(issue.envoi.lien)
    setIssue({ ...issue, copie })
    if (!copie) setNote('Copie refusée par le navigateur : sélectionnez le lien et copiez-le.')
  }

  if (issue) {
    return (
      <>
        <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
          <h1 className="text-ecran leading-tight font-extrabold">Envoyer le devis</h1>
          <Resultat issue={issue} onCopie={() => void copierDeNouveau()} />
          {note && <Alerte ton="alerte">{note}</Alerte>}
        </main>
        <BarreActions>
          <Bouton pleineLargeur onClick={() => navigate(`/devis/${devis.id}`)}>
            Voir le devis
          </Bouton>
        </BarreActions>
      </>
    )
  }

  return (
    <form noValidate onSubmit={(ev) => void handleSubmit(parEmail)(ev)}>
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <h1 className="text-ecran leading-tight font-extrabold">Envoyer le devis</h1>
        <CarteFichier devis={devis} nom={prerempli.nom_fichier} />
        <ChampTexte libelle="Destinataire" type="email" inputMode="email" autoComplete="email" placeholder="client@exemple.fr" erreur={e.destinataire?.message} {...register('destinataire')} />
        <ChampTexte libelle="Objet" erreur={e.objet?.message} {...register('objet')} />
        <ZoneTexte libelle="Message" rows={7} erreur={e.message?.message} {...register('message')} />
        <section aria-label="Information RGPD incluse" className="flex items-center gap-3 rounded-card bg-primary-soft p-4">
          <Icone nom="bouclier" className="size-6 shrink-0 text-accent" />
          <span>
            <span className="block text-corps font-bold">Information RGPD incluse</span>
            <span className="block text-meta text-label">Ajoutée sous votre message et dans le PDF : données traitées, droits du client et contact.</span>
          </span>
        </section>
        {demande ? (
          <ConfirmationEnvoi
            demande={demande}
            enCours={envoyer.isPending}
            onAnnuler={() => setDemande(null)}
            onConfirmer={() => (demande === 'lien' ? creerLien() : void partagerOuTelecharger())}
          />
        ) : (
          <div className="flex gap-3">
            <BoutonSecondaire icone="lien" onClick={() => {
                reinitialiser()
                setDemande('lien')
              }}>
              Copier le lien
            </BoutonSecondaire>
            <BoutonSecondaire icone="televerser" disabled={!fichier} onClick={() => {
                reinitialiser()
                setDemande(fichier && peutPartagerFichier(fichier) ? 'partage' : 'telechargement')
              }}>
              Partager le PDF
            </BoutonSecondaire>
          </div>
        )}
        {note && <Alerte ton="alerte">{note}</Alerte>}
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
      </main>
      <BarreActions>
        <Bouton type="submit" pleineLargeur enCours={envoyer.isPending && demande === null}>
          <Icone nom="navigation" className="size-5 text-text" />
          Envoyer par e-mail
        </Bouton>
      </BarreActions>
    </form>
  )
}

/** Le formulaire une fois le prérempli du serveur reçu (devis envoyable seulement). */
function Preparation({ devis }: { devis: Devis }) {
  const prerempli = useEnvoiPrerempli(devis.id)
  if (prerempli.data) return <Formulaire devis={devis} prerempli={prerempli.data} />
  return (
    <main className="px-6 pt-5">
      {prerempli.isPending && <Chargement libelle="Préparation de l’envoi…" />}
      {prerempli.isError && <EchecChargement message={prerempli.error.message} onReessayer={() => void prerempli.refetch()} />}
    </main>
  )
}

function Contenu({ devis }: { devis: Devis }) {
  const navigate = useNavigate()
  const envoyable = estEnvoyable(devis)
  return (
    <>
      <EnTeteDevis devis={devis} retour={`/devis/${devis.id}/apercu`} />
      {!envoyable ? (
        <>
          <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
            <h1 className="text-ecran leading-tight font-extrabold">Envoyer le devis</h1>
            <Alerte ton="info">{devis.archive_le ? 'Ce devis est archivé : il ne s’envoie plus.' : 'La réponse du client est enregistrée : ce devis ne s’envoie plus.'}</Alerte>
          </main>
          <BarreActions>
            <Bouton variante="secondaire" pleineLargeur onClick={() => navigate(`/devis/${devis.id}`)}>
              Voir le devis
            </Bouton>
          </BarreActions>
        </>
      ) : (
        <Preparation devis={devis} />
      )}
    </>
  )
}

/**
 * E13 — Envoyer le devis (US-32, US-44). Trois façons, toutes décidées par l'artisan (RG_01) :
 * email envoyé par Rudder, lien copié, PDF partagé depuis le téléphone ; les deux dernières
 * après confirmation, et comptées comme un envoi (DEC-035). Le texte prérempli vient du serveur.
 */
export function EnvoiDevis() {
  return <GabaritDevis retour={(id) => `/devis/${id}/apercu`} contenu={(d) => (d.numero ? <Contenu key={d.id} devis={d} /> : <Navigate to={`/devis/${d.id}`} replace />)} />
}
