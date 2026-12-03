import { useState } from 'react'
import { Link, Navigate, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { BarreActions } from '../../ui/BarreActions'
import { Bientot } from '../../ui/Bientot'
import { Bouton } from '../../ui/Bouton'
import { cx } from '../../ui/classes'
import { Icone } from '../../ui/Icone'
import { dateCourte, type Devis, numeroDevis, titreDevis } from '../devis'
import { useActionDevis } from '../requetes'
import { ActionSuite, BadgeStatut, Confirmation, GabaritDevis } from './commun'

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

function Contenu({ devis }: { devis: Devis }) {
  const navigate = useNavigate()
  const action = useActionDevis(devis.id)
  const [confirmer, setConfirmer] = useState(false)
  const accepte = devis.statut === 'ACCEPTE'
  const archive = devis.archive_le !== null
  const derniere = devis.versions.at(-1)?.id === devis.id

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
          {accepte ? <Bientot id="e15.acompte" icone="horloge" sousTitre="Montant et date d’exigibilité" /> : <Bientot id="e15bis.motif" icone="bulle" sousTitre="Raison donnée en refusant le devis" />}
        </section>

        {archive ? (
          <Alerte ton="info">Dossier clos le {dateCourte(devis.archive_le ?? '')}.</Alerte>
        ) : (
          <>
            <h2 className="mt-2 text-[17px] font-extrabold">Et maintenant ?</h2>
            {accepte ? (
              <>
                <Bientot id="e15.planifier" icone="calendrier" sousTitre="Date de début des travaux" />
                <Bientot id="e15.copie-signee" icone="navigation" sousTitre="Au client, par e-mail" />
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
