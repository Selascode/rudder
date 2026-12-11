import { type FormEvent, useId, useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { useCreerFactureDepuisDevis } from '../../m10/requetes'
import { telechargerFichier } from '../../m6/partage'
import { formaterEuros } from '../../montants'
import { useCreerIntervention } from '../../planning/requetes'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampTexte } from '../../ui/ChampTexte'
import { cx } from '../../ui/classes'
import { FenetreFlottante } from '../../ui/FenetreFlottante'
import { Icone } from '../../ui/Icone'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { dateCourte, type Devis, numeroDevis, titreDevis } from '../devis'
import {
  useActionDevis,
  useEnvoyerCopieAcceptee,
  useSignatureDevis,
  useTelechargerPdfSigneDevis,
} from '../requetes'
import { ActionSuite, BadgeStatut, Confirmation, GabaritDevis } from './commun'
import { PanneauRelancesDevis } from './PanneauRelancesDevis'

/** Frise Créé → Validé → Envoyé → Accepté / Refusé : étapes franchies, dates de l'API. */
function Frise({ devis }: { devis: Devis }) {
  const refuse = devis.statut === 'REFUSE'
  const etapes = [
    { libelle: 'Créé', date: devis.created_at },
    { libelle: 'Validé', date: devis.valide_le },
    { libelle: 'Envoyé', date: devis.envoye_le },
    { libelle: refuse ? 'Refusé' : 'Accepté', date: devis.reponse_client_le },
  ]
  return (
    <ol aria-label="Étapes du devis" className="grid grid-cols-4 gap-1">
      {etapes.map((e, i) => {
        const derniere = i === etapes.length - 1
        const erreur = derniere && refuse
        return (
          <li key={e.libelle} className="flex flex-col items-center gap-1 text-center">
            <span className={cx('flex size-7 items-center justify-center rounded-full', erreur ? 'bg-error' : 'bg-success')}>
              <Icone nom={erreur ? 'croix' : 'coche'} className="size-4 text-surface" />
            </span>
            <span className={cx('text-meta font-semibold', erreur ? 'text-error' : 'text-label')}>{e.libelle}</span>
            {e.date && <span className="text-[11px] text-secondary">{dateCourte(e.date)}</span>}
          </li>
        )
      })}
    </ol>
  )
}

function FenetrePlanifier({ devis, onFermer, onPlanifie }: { devis: Devis; onFermer: () => void; onPlanifie: () => void }) {
  const id = useId()
  const creer = useCreerIntervention()
  const aujourdHui = new Date().toLocaleDateString('fr-CA', { timeZone: 'Europe/Paris' })
  const [titre, setTitre] = useState(devis.objet ?? `Chantier ${numeroDevis(devis)}`)
  const [date, setDate] = useState(aujourdHui)
  const [heureDebut, setHeureDebut] = useState('08:30')
  const [heureFin, setHeureFin] = useState('17:00')
  const [notes, setNotes] = useState('')
  const [erreur, setErreur] = useState<string | null>(null)

  const soumettre = (e: FormEvent) => {
    e.preventDefault()
    if (!titre.trim()) return setErreur('Indiquez le titre du chantier.')
    const debut = new Date(`${date}T${heureDebut}:00`)
    const fin = new Date(`${date}T${heureFin}:00`)
    if (Number.isNaN(debut.getTime()) || Number.isNaN(fin.getTime()) || fin <= debut) {
      return setErreur('L’heure de fin doit être postérieure à l’heure de début.')
    }
    setErreur(null)
    creer.mutate(
      {
        titre: titre.trim(),
        date_debut: debut.toISOString(),
        date_fin: fin.toISOString(),
        client_id: devis.client_id ?? null,
        chantier_id: devis.chantier_id ?? null,
        devis_id: devis.id,
        statut: 'PLANIFIEE',
        notes: notes.trim() || null,
      },
      {
        onSuccess: () => {
          onPlanifie()
          onFermer()
        },
        onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible de planifier le chantier.')),
      },
    )
  }

  return (
    <FenetreFlottante id={id} titre="Planifier le chantier" onFermer={onFermer}>
      <form onSubmit={soumettre} className="flex flex-col gap-3">
        <ChampTexte libelle="Titre" value={titre} onChange={(e) => setTitre(e.target.value)} />
        <ChampTexte libelle="Date de début" type="date" value={date} onChange={(e) => setDate(e.target.value)} />
        <div className="grid grid-cols-2 gap-3">
          <ChampTexte libelle="Début" type="time" value={heureDebut} onChange={(e) => setHeureDebut(e.target.value)} />
          <ChampTexte libelle="Fin" type="time" value={heureFin} onChange={(e) => setHeureFin(e.target.value)} />
        </div>
        <ZoneTexte libelle="Notes (facultatif)" rows={2} value={notes} onChange={(e) => setNotes(e.target.value)} />
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
        <Bouton type="submit" pleineLargeur enCours={creer.isPending}>
          Ajouter au planning
        </Bouton>
      </form>
    </FenetreFlottante>
  )
}

function FenetreCopieAcceptee({
  devis,
  onFermer,
  onEnvoye,
}: {
  devis: Devis
  onFermer: () => void
  onEnvoye: (dest: string) => void
}) {
  const id = useId()
  const envoyer = useEnvoyerCopieAcceptee(devis.id)
  const emailSnapshot =
    typeof devis.snapshot_legal === 'object' &&
    devis.snapshot_legal !== null &&
    'client' in devis.snapshot_legal &&
    typeof (devis.snapshot_legal as { client?: { email?: unknown } }).client?.email === 'string'
      ? ((devis.snapshot_legal as { client: { email: string } }).client.email)
      : ''
  const [email, setEmail] = useState(emailSnapshot)
  const [erreur, setErreur] = useState<string | null>(null)

  const soumettre = (e: FormEvent) => {
    e.preventDefault()
    if (!email.trim()) return setErreur('Indiquez l’adresse e-mail du client.')
    setErreur(null)
    envoyer.mutate(email.trim(), {
      onSuccess: (res) => {
        onEnvoye(res.destinataire)
        onFermer()
      },
      onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible d’envoyer la copie confirmée.')),
    })
  }

  return (
    <FenetreFlottante id={id} titre="Envoyer la copie confirmée" onFermer={onFermer}>
      <form onSubmit={soumettre} className="flex flex-col gap-3">
        <p className="text-libelle text-secondary">
          Le client recevra la copie PDF du devis {numeroDevis(devis)} accompagnée de la confirmation horodatée de son acceptation.
        </p>
        <ChampTexte
          libelle="E-mail du client"
          type="email"
          placeholder="client@exemple.fr"
          value={email}
          onChange={(e) => setEmail(e.target.value)}
        />
        {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
        <Bouton type="submit" pleineLargeur enCours={envoyer.isPending}>
          Envoyer par e-mail
        </Bouton>
      </form>
    </FenetreFlottante>
  )
}

function Contenu({ devis }: { devis: Devis }) {
  const navigate = useNavigate()
  const action = useActionDevis(devis.id)
  const [confirmer, setConfirmer] = useState(false)
  const [planifierOuvert, setPlanifierOuvert] = useState(false)
  const [planifie, setPlanifie] = useState(false)
  const [copieOuverte, setCopieOuverte] = useState(false)
  const [copieEnvoyeeA, setCopieEnvoyeeA] = useState<string | null>(null)
  const accepte = devis.statut === 'ACCEPTE'
  const archive = devis.archive_le !== null
  const derniere = devis.versions.at(-1)?.id === devis.id
  const signature = useSignatureDevis(devis.id, accepte)
  const pdfSigne = useTelechargerPdfSigneDevis(devis.id)
  const creerFacture = useCreerFactureDepuisDevis(devis.id)
  const [erreurFacture, setErreurFacture] = useState<string | null>(null)

  function lancerFacture(type_facture: 'ACOMPTE' | 'FINALE') {
    setErreurFacture(null)
    creerFacture.mutate(
      {
        type_facture,
        pourcentage_acompte: type_facture === 'ACOMPTE' ? (devis.acompte_pourcentage ?? '30') : null,
      },
      {
        onSuccess: (f) => navigate(`/factures/${f.id}`),
        onError: (err) => setErreurFacture(messageErreur(err.erreur, 'Impossible de préparer la facture.')),
      },
    )
  }

  function telechargerAttestationSignee() {
    pdfSigne.mutate(undefined, {
      onSuccess: (blob) => {
        telechargerFichier(new File([blob], `Devis-signe-${numeroDevis(devis)}.pdf`, { type: 'application/pdf' }))
      },
    })
  }

  if (!accepte && devis.statut !== 'REFUSE') return <Navigate to={`/devis/${devis.id}`} replace />

  return (
    <>
      <header className="bg-ink px-6 pt-12 pb-20 text-center text-on-ink">
        <div className="flex justify-end">
          <Link to="/devis" aria-label="Fermer" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
            <Icone nom="croix" className="size-6 text-on-ink" />
          </Link>
        </div>
        <span className={cx('mx-auto flex size-20 items-center justify-center rounded-full', accepte ? 'bg-primary' : 'bg-error-bg')}>
          <Icone nom={accepte ? 'coche' : 'croix'} className={cx('size-10', accepte ? 'text-text' : 'text-error')} />
        </span>
        <h1 className="mt-4 text-ecran leading-tight font-extrabold">{accepte ? 'Devis accepté' : 'Devis non accepté'}</h1>
        {devis.reponse_client_le && (
          <p className="mt-1 text-libelle text-on-ink-muted">
            Réponse {devis.client_nom ? `de ${devis.client_nom} ` : ''}enregistrée le {dateCourte(devis.reponse_client_le)}
          </p>
        )}
      </header>
      <main className="-mt-12 flex flex-col gap-4 px-6 pb-36">
        <section className="flex flex-col gap-4 rounded-card border border-border bg-surface p-5 shadow-[0_8px_24px_rgb(23_36_58/0.08)]">
          <div className="flex items-start justify-between gap-3">
            <div className="min-w-0">
              <p className="text-[17px] font-bold break-words">{titreDevis(devis)}</p>
              <p className="text-meta text-secondary">N° {numeroDevis(devis)}</p>
            </div>
            <BadgeStatut devis={devis} />
          </div>
          <Frise devis={devis} />
          <div className="flex items-baseline justify-between border-t border-border pt-3">
            <span className="text-corps font-bold">Montant TTC</span>
            <span className="text-[22px] font-extrabold">{formaterEuros(devis.total_ttc)}</span>
          </div>
          {accepte ? (
            <div className="flex items-center gap-3 rounded-field border border-border bg-bg p-3">
              <Icone nom="horloge" className="size-5 shrink-0 text-accent" />
              <div className="min-w-0 flex-1">
                <p className="text-libelle font-bold text-text">Acompte exigible</p>
                {devis.montant_acompte_ttc ? (
                  <p className="text-meta text-secondary">
                    {formaterEuros(devis.montant_acompte_ttc)}
                    {devis.acompte_pourcentage
                      ? ` (${Number(devis.acompte_pourcentage).toString().replace('.', ',')} % du TTC à la commande)`
                      : ' à la commande'}
                  </p>
                ) : (
                  <p className="text-meta text-secondary">Aucun acompte prévu sur ce devis.</p>
                )}
              </div>
            </div>
          ) : (
            <div className="flex items-start gap-3 rounded-field border border-border bg-bg p-3">
              <Icone nom="bulle" className="mt-0.5 size-5 shrink-0 text-accent" />
              <div className="min-w-0 flex-1">
                <p className="text-libelle font-bold text-text">Motif indiqué par le client</p>
                <p className="text-meta whitespace-pre-wrap text-secondary">
                  {devis.motif_refus ?? 'Aucun motif renseigné.'}
                </p>
              </div>
            </div>
          )}
        </section>

        {archive ? (
          <Alerte ton="info">Dossier clos le {dateCourte(devis.archive_le ?? '')}.</Alerte>
        ) : (
          <>
            <h2 className="mt-2 text-[17px] font-extrabold">Et maintenant ?</h2>
            {accepte ? (
              <>
                {planifie && (
                  <Alerte ton="succes">
                    Chantier ajouté au planning.{' '}
                    <Link to="/planning" className="underline">
                      Voir le planning
                    </Link>
                  </Alerte>
                )}
                {copieEnvoyeeA && (
                  <Alerte ton="succes">Copie confirmée envoyée à {copieEnvoyeeA}.</Alerte>
                )}
                <ActionSuite
                  mise
                  icone="calendrier"
                  titre="Planifier le chantier"
                  sousTitre="Date de début des travaux"
                  onClick={() => setPlanifierOuvert(true)}
                />
                <ActionSuite
                  icone="navigation"
                  titre="Envoyer la copie confirmée"
                  sousTitre="Copie PDF horodatée par e-mail au client"
                  onClick={() => setCopieOuverte(true)}
                />
                {signature.data && (
                  <Carte titre="Signature électronique eIDAS">
                    <p className="text-corps font-bold text-text">
                      Signé par {signature.data.signataire_nom} le {dateCourte(signature.data.signe_le)}
                    </p>
                    <p className="text-meta text-secondary">
                      Canal OTP : {signature.data.canal_otp === 'SMS' ? 'SMS' : 'E-mail'} · Mention : « {signature.data.mention_accord} »
                    </p>
                    <p className="truncate font-mono text-[11px] text-secondary">
                      Empreinte SHA-256 : {signature.data.hash_pdf_signe ?? signature.data.hash_pdf_original}
                    </p>
                    {signature.data.pdf_signe_disponible && (
                      <Bouton variante="secondaire" enCours={pdfSigne.isPending} onClick={telechargerAttestationSignee}>
                        Télécharger le PDF signé
                      </Bouton>
                    )}
                  </Carte>
                )}
                <Carte titre="Facturation">
                  <p className="text-meta text-secondary">Générez directement une facture d’acompte ou finale (Factur-X) à partir de ce devis accepté.</p>
                  {erreurFacture && <Alerte ton="erreur">{erreurFacture}</Alerte>}
                  <div className="flex flex-wrap gap-3">
                    {devis.acompte_pourcentage && (
                      <Bouton
                        variante="secondaire"
                        className="flex-1"
                        disabled={creerFacture.isPending}
                        onClick={() => lancerFacture('ACOMPTE')}
                      >
                        Facture d’acompte
                      </Bouton>
                    )}
                    <Bouton
                      className="flex-1"
                      disabled={creerFacture.isPending}
                      onClick={() => lancerFacture('FINALE')}
                    >
                      Créer la facture finale
                    </Bouton>
                  </div>
                </Carte>
              </>
            ) : (
              <>
                {derniere && (
                  <ActionSuite
                    mise
                    icone="crayon"
                    titre="Rectifier le devis"
                    sousTitre={`Créer une version ${devis.numero_version + 1} à partir de celui-ci`}
                    onClick={() => action.mutate('nouvelle-version', { onSuccess: (d) => navigate(`/devis/${d.id}`) })}
                  />
                )}
                {confirmer ? (
                  <Confirmation
                    message="Clore le dossier ? Le devis est archivé et ne pourra plus être modifié."
                    libelle="Clore le dossier"
                    enCours={action.isPending}
                    onAnnuler={() => setConfirmer(false)}
                    onConfirmer={() => action.mutate('archiver', { onSuccess: () => setConfirmer(false) })}
                  />
                ) : (
                  <ActionSuite icone="archive" titre="Clore le dossier" sousTitre="Archiver le devis" onClick={() => setConfirmer(true)} />
                )}
              </>
            )}
          </>
        )}
        <PanneauRelancesDevis devis={devis} permettreEnvoi={false} />
        {action.error && <Alerte ton="erreur">{messageErreur(action.error.erreur)}</Alerte>}
      </main>
      <BarreActions>
        <Bouton variante="secondaire" className="shrink-0 px-4!" onClick={() => navigate(`/devis/${devis.id}`)}>
          Voir le devis
        </Bouton>
        {/* Sans icônes : les deux libellés de la maquette tiennent ainsi sur une ligne à 390 px. */}
        <Bouton className="flex-1 px-3! whitespace-nowrap" onClick={() => navigate('/accueil')}>
          Retour à l’accueil
        </Bouton>
      </BarreActions>
      {planifierOuvert && (
        <FenetrePlanifier devis={devis} onFermer={() => setPlanifierOuvert(false)} onPlanifie={() => setPlanifie(true)} />
      )}
      {copieOuverte && (
        <FenetreCopieAcceptee
          devis={devis}
          onFermer={() => setCopieOuverte(false)}
          onEnvoye={(dest) => setCopieEnvoyeeA(dest)}
        />
      )}
    </>
  )
}

/**
 * E15 et E15 bis — Retour du client (US-18) : réponse enregistrée par l'artisan. Refus :
 * rectifier (nouvelle version, US-19) ou clore le dossier (archivage, US-20). Acompte,
 * planification, copie signée et motif du client : « Bientôt ». « Signé » n'est pas affiché :
 * aucune signature n'est recueillie en V1 (US-38).
 */
export function RetourClient() {
  return <GabaritDevis retour={(id) => `/devis/${id}`} contenu={(d) => <Contenu key={d.id} devis={d} />} />
}
