import { type ReactNode, useState } from 'react'
import { Link, useLocation, useNavigate } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { BoutonSignalement } from '../../m2/BoutonSignalement'
import { libelleType, uniteCourte } from '../../m3/catalogue'
import { useMoi } from '../../m1/requetes'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { cx } from '../../ui/classes'
import { Icone } from '../../ui/Icone'
import { type Devis, dateCourte, estModifiable, type Ligne, libelleRemise, libelleTaux, quantiteAffichee } from '../devis'
import { type ActionDevis, useActionDevis, useCreerAvenant, useSupprimerDevis } from '../requetes'
import { revisionAReprendre, urlRevision } from '../revision'
import { ActionSuite, BadgeAvenant, BadgeStatut, Confirmation, EnTeteDevis, type EntreeMenu, GabaritDevis, MenuActions, Totaux } from './commun'
import { CarteConditions } from './ConditionsDevis'
import { PanneauRelancesDevis } from './PanneauRelancesDevis'
import { SuggestionsOublis } from './SuggestionsOublis'

function Valeur({ libelle, children, droite = false }: { libelle: string; children: ReactNode; droite?: boolean }) {
  return (
    <div className={cx('min-w-0', droite && 'text-right')}>
      <p className="text-[11px] font-bold tracking-wider text-label uppercase">{libelle}</p>
      <div className="text-corps font-semibold">{children}</div>
    </div>
  )
}

/** Carte d'une ligne (E10) : quantité, unité, prix, TVA, remise et total calculé par le serveur. */
function CarteLigne({ ligne, lien }: { ligne: Ligne; lien: string | null }) {
  const contenu = (
    <>
      <div className="flex items-start justify-between gap-2">
        <p className="min-w-0 text-[17px] font-bold break-words">{ligne.designation}</p>
        <span className="flex shrink-0 flex-wrap justify-end gap-1">
          {ligne.prix_a_renseigner && <Badge ton="alerte">Prix à renseigner</Badge>}
          <Badge>{libelleType(ligne.type_ligne)}</Badge>
        </span>
      </div>
      <div className="grid grid-cols-3 gap-2">
        <Valeur libelle="Qté">{quantiteAffichee(ligne.quantite)}</Valeur>
        <Valeur libelle="Unité">{uniteCourte(ligne.unite)}</Valeur>
        <Valeur libelle="PU HT">
          {ligne.prix_unitaire_ht === null ? (
            <span className="inline-block rounded-field border border-dashed border-warning bg-warning-bg px-2 text-libelle font-bold text-warning-text">À renseigner</span>
          ) : (
            formaterEuros(ligne.prix_unitaire_ht)
          )}
        </Valeur>
      </div>
      <div className="grid grid-cols-3 gap-2 border-t border-border pt-3">
        <Valeur libelle="TVA">{libelleTaux(ligne.taux_tva)}</Valeur>
        <Valeur libelle="Remise">{libelleRemise(ligne.remise)}</Valeur>
        <Valeur libelle="Total HT" droite>
          <span className="text-[17px] font-extrabold">{ligne.prix_a_renseigner ? '—' : formaterEuros(ligne.total_ligne_ht)}</span>
        </Valeur>
      </div>
    </>
  )
  const classes = cx(
    'flex flex-col gap-3 rounded-card border bg-surface p-5 shadow-[0_2px_8px_rgb(23_36_58/0.04)]',
    ligne.prix_a_renseigner ? 'border-[1.5px] border-warning border-l-4' : 'border-border',
  )
  return lien ? (
    <Link to={lien} aria-label={`Modifier la ligne ${ligne.designation}`} className={cx(classes, 'focus-visible:outline-2 focus-visible:outline-border-focus')}>
      {contenu}
    </Link>
  ) : (
    <article aria-label={ligne.designation} className={classes}>{contenu}</article>
  )
}

/** Client, chantier et objet ; lien vers E10 bis 1 / 2 tant que le devis est modifiable. */
function CarteClient({ devis, modifiable }: { devis: Devis; modifiable: boolean }) {
  const lignes = (
    <>
      <div className="flex items-center gap-3">
        <Icone nom="repertoire" className="size-5 shrink-0 text-secondary" />
        <span className={cx('min-w-0 flex-1 text-corps font-semibold', !devis.client_nom && 'text-secondary')}>{devis.client_nom ?? 'Sélectionner un client'}</span>
        {modifiable && <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />}
      </div>
      <div className="flex items-center gap-3">
        <Icone nom="repere" className="size-5 shrink-0 text-secondary" />
        <span className="min-w-0 flex-1 text-libelle font-medium text-label">{devis.chantier_libelle ?? 'Chantier : adresse du client'}</span>
      </div>
    </>
  )
  return (
    <Carte titre="Client">
      {devis.objet && <p className="text-corps font-bold">{devis.objet}</p>}
      {modifiable ? (
        <Link
          to={`/devis/${devis.id}/client`}
          aria-label={devis.client_nom ? `Client : ${devis.client_nom}, modifier` : 'Sélectionner un client'}
          className={cx('flex flex-col gap-3 rounded-field border-[1.5px] px-4 py-3', devis.client_id ? 'border-border-control' : 'border-warning')}
        >
          {lignes}
        </Link>
      ) : (
        <div className="flex flex-col gap-3">{lignes}</div>
      )}
    </Carte>
  )
}

/** Remarques de la dictée (DEC-050) : note interne, jamais imprimée sur le devis. */
function CarteRemarques({ devis }: { devis: Devis }) {
  if (devis.notes.length === 0) return null
  return (
    <Carte titre="Remarques">
      {devis.notes.map((n) => (
        <p key={n.id} className="flex gap-2 text-corps">
          <Icone nom="bulle" className="mt-0.5 size-4 shrink-0 text-accent" />
          <span className="min-w-0 break-words">{n.texte}</span>
        </p>
      ))}
      <p className="text-meta text-secondary">Note interne, n’apparaît pas sur le devis envoyé au client.</p>
    </Carte>
  )
}

/** Versions du dossier (RG_05) : chacune reste consultable, la plus récente est signalée. */
function Versions({ devis }: { devis: Devis }) {
  if (devis.versions.length < 2) return null
  return (
    <Carte titre="Versions du dossier">
      <ul className="-my-2 divide-y divide-border">
        {devis.versions.map((v) => (
          <li key={v.id}>
            {v.id === devis.id ? (
              <p aria-current="page" className="flex min-h-12 items-center justify-between text-corps font-bold">
                Version {v.numero_version} <span className="text-meta text-secondary">affichée</span>
              </p>
            ) : (
              <Link to={`/devis/${v.id}`} className="flex min-h-12 items-center justify-between text-corps font-semibold text-accent">
                Version {v.numero_version}
                <BadgeStatut devis={{ statut: v.statut, archive_le: v.archive_le }} />
              </Link>
            )}
          </li>
        ))}
      </ul>
    </Carte>
  )
}

/** État transmis à E10 : validation réussie (E11) ou avertissement après une ligne (E10 bis). */
function etatEdition(etat: unknown): { valide: boolean; avertissement: string | null } {
  if (typeof etat !== 'object' || etat === null) return { valide: false, avertissement: null }
  const valide: unknown = Reflect.get(etat, 'valide')
  const avertissement: unknown = Reflect.get(etat, 'avertissement')
  return { valide: valide === true, avertissement: typeof avertissement === 'string' ? avertissement : null }
}

function Contenu({ devis }: { devis: Devis }) {
  const navigate = useNavigate()
  const etat = etatEdition(useLocation().state)
  const franchise = useMoi().data?.entreprise.regime_tva === 'FRANCHISE_BASE'
  const action = useActionDevis(devis.id)
  const creerAvenant = useCreerAvenant(devis.id)
  const supprimer = useSupprimerDevis(devis.id)
  const [confirmation, setConfirmation] = useState<'supprimer' | 'archiver' | null>(null)
  const modifiable = estModifiable(devis)
  const derniere = devis.versions.at(-1)?.id === devis.id
  const archive = devis.archive_le !== null
  const erreur = action.error ?? supprimer.error ?? creerAvenant.error
  const peutCreerAvenant =
    devis.type_devis === 'STANDARD' &&
    !archive &&
    derniere &&
    (devis.statut === 'VALIDE' || devis.statut === 'ENVOYE' || devis.statut === 'ACCEPTE')

  const lancer = (a: ActionDevis, vers: (d: Devis) => string) => action.mutate(a, { onSuccess: (d) => navigate(vers(d)) })

  const menu: EntreeMenu[] = [
    { libelle: 'Dupliquer', icone: 'copie', onClick: () => lancer('dupliquer', (d) => `/devis/${d.id}`) },
    ...(modifiable ? [{ libelle: 'Supprimer le brouillon', icone: 'corbeille' as const, danger: true, onClick: () => setConfirmation('supprimer') }] : []),
    ...(!modifiable && !archive ? [{ libelle: 'Archiver', icone: 'archive' as const, onClick: () => setConfirmation('archiver') }] : []),
  ]

  return (
    <>
      <EnTeteDevis devis={devis} retour="/devis" action={<MenuActions entrees={menu} />} />
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        {etat.avertissement && <Alerte ton="alerte">{etat.avertissement}</Alerte>}
        {devis.type_devis === 'AVENANT' && (
          <Carte>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div className="flex items-center gap-2">
                <BadgeAvenant />
                <span className="text-corps font-bold text-text">Avenant au devis principal</span>
              </div>
              {devis.devis_principal_id && (
                <Link to={`/devis/${devis.devis_principal_id}`} className="text-libelle font-bold text-accent underline">
                  {devis.numero_devis_principal ?? 'Voir le devis principal'}
                </Link>
              )}
            </div>
          </Carte>
        )}
        {revisionAReprendre(devis) && (
          <Link to={urlRevision(devis.id)} className="flex min-h-16 items-center gap-3 rounded-cta border-[1.5px] border-primary bg-primary-soft px-4 py-3">
            <Icone nom="liste" className="size-5 shrink-0 text-accent" />
            <span className="flex-1">
              <span className="block text-corps font-bold">Reprendre la révision guidée</span>
              <span className="block text-meta text-secondary">{devis.client_id ? 'Des lignes signalées par l’IA restent à vérifier' : 'Client à confirmer, puis chaque ligne'}</span>
            </span>
            <Icone nom="chevron" className="size-5 shrink-0 text-label" />
          </Link>
        )}
        {etat.valide && devis.numero && <Alerte ton="succes">Devis validé : n° {devis.numero}. Il ne se modifie plus (RG_05).</Alerte>}
        {!modifiable && !etat.valide && (
          <Alerte ton="info">
            {archive
              ? `Devis archivé le ${dateCourte(devis.archive_le ?? '')} : consultation seulement.`
              : `Devis ${devis.numero ?? ''} validé${devis.valide_le ? ` le ${dateCourte(devis.valide_le)}` : ''} : il ne se modifie plus. Toute correction passe par une nouvelle version.`}
          </Alerte>
        )}
        {!derniere && (
          <Alerte ton="alerte">
            Une version plus récente existe.{' '}
            <Link to={`/devis/${devis.versions.at(-1)?.id ?? devis.id}`} className="underline">
              Voir la dernière version
            </Link>
          </Alerte>
        )}
        {confirmation === 'supprimer' && (
          <Confirmation
            message="Supprimer ce brouillon ? Ses lignes sont supprimées aussi ; cette action est définitive."
            libelle="Supprimer"
            enCours={supprimer.isPending}
            onAnnuler={() => setConfirmation(null)}
            onConfirmer={() => supprimer.mutate(undefined, { onSuccess: () => navigate('/devis', { replace: true }) })}
          />
        )}
        {confirmation === 'archiver' && (
          <Confirmation
            message="Archiver ce devis ? Il sort de la liste et ne pourra plus être modifié ni suivi."
            libelle="Archiver"
            enCours={action.isPending}
            onAnnuler={() => setConfirmation(null)}
            onConfirmer={() => action.mutate('archiver', { onSuccess: () => setConfirmation(null) })}
          />
        )}
        {erreur && <Alerte ton="erreur">{messageErreur(erreur.erreur)}</Alerte>}

        <CarteClient devis={devis} modifiable={modifiable} />
        <CarteRemarques devis={devis} />

        <div className="flex items-baseline justify-between">
          <h2 className="text-[19px] font-extrabold">Lignes de prestations</h2>
          <span className="text-libelle text-secondary">
            {devis.lignes.length} {devis.lignes.length > 1 ? 'lignes' : 'ligne'}
          </span>
        </div>
        {devis.lignes.length === 0 && <p className="text-corps text-secondary">Aucune ligne pour l’instant.</p>}
        {devis.lignes.map((l) => (
          <CarteLigne key={l.id} ligne={l} lien={modifiable ? `/devis/${devis.id}/lignes/${l.id}` : null} />
        ))}
        {modifiable && (
          <>
            <Link
              to={`/devis/${devis.id}/catalogue`}
              className="flex h-14 items-center justify-center gap-2 rounded-cta border-[1.5px] border-dashed border-border-control text-corps font-bold text-text"
            >
              <Icone nom="plus" className="size-5 text-text" />
              Ajouter une ligne ou depuis le catalogue
            </Link>
            <SuggestionsOublis devisId={devis.id} />
          </>
        )}

        <Versions devis={devis} />
        {devis.demande_source_id && <BoutonSignalement demandeId={devis.demande_source_id} />}
        {!modifiable && (
          <>
            <Totaux devis={devis} franchise={franchise} />
            <CarteConditions devis={devis} modifiable={false} />
              {!archive && derniere && devis.statut !== 'ACCEPTE' && (
              <ActionSuite
                icone="crayon"
                titre="Nouvelle version"
                sousTitre={`Corriger ce devis : version ${devis.numero_version + 1}, le devis validé reste inchangé`}
                enCours={action.isPending && action.variables === 'nouvelle-version'}
                onClick={() => lancer('nouvelle-version', (d) => `/devis/${d.id}`)}
              />
            )}
            {(peutCreerAvenant || devis.avenants.length > 0) && (
              <Carte titre={`Avenants (${devis.avenants.length})`}>
                {devis.avenants.length > 0 ? (
                  <ul className="divide-y divide-border">
                    {devis.avenants.map((av) => (
                      <li key={av.id}>
                        <Link to={`/devis/${av.id}`} className="flex items-center justify-between gap-3 py-2.5">
                          <div className="min-w-0">
                            <p className="truncate text-corps font-bold text-text">{av.objet ?? 'Avenant sans objet'}</p>
                            <p className="text-meta text-secondary">{av.numero ?? 'Brouillon'}</p>
                          </div>
                          <div className="flex shrink-0 items-center gap-2">
                            <BadgeStatut devis={av} />
                            <span className="text-libelle font-extrabold text-text">{formaterEuros(av.total_ttc)}</span>
                          </div>
                        </Link>
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="text-meta text-secondary">Aucun avenant rattaché à ce devis.</p>
                )}
                {peutCreerAvenant && (
                  <Bouton
                    variante="secondaire"
                    enCours={creerAvenant.isPending}
                    pleineLargeur
                    onClick={() =>
                      creerAvenant.mutate(
                        { objet: devis.objet ? `Avenant — ${devis.objet}` : null },
                        { onSuccess: (av) => navigate(`/devis/${av.id}`) },
                      )
                    }
                  >
                    Créer un avenant
                  </Bouton>
                )}
              </Carte>
            )}
            {devis.statut === 'ENVOYE' && !archive && (
              <>
                <Carte titre="Réponse du client">
                  <p className="text-libelle text-secondary">Le client vous a répondu ? Enregistrez sa décision.</p>
                  <div className="flex gap-3">
                    <Bouton variante="secondaire" className="flex-1" disabled={action.isPending} onClick={() => lancer('refuser', (d) => `/devis/${d.id}/retour`)}>
                      Refusé
                    </Bouton>
                    <Bouton className="flex-1" disabled={action.isPending} onClick={() => lancer('accepter', (d) => `/devis/${d.id}/retour`)}>
                      Accepté
                    </Bouton>
                  </div>
                </Carte>
                <PanneauRelancesDevis devis={devis} />
              </>
            )}
          </>
        )}
      </main>

      <BarreActions>
        {modifiable ? (
          <>
            <div className="flex min-w-0 flex-1 flex-col justify-center">
              <span className="text-meta text-secondary">Total TTC provisoire</span>
              <span className="text-[22px] leading-tight font-extrabold">{formaterEuros(devis.total_ttc)}</span>
            </div>
            <Bouton onClick={() => navigate(`/devis/${devis.id}/recapitulatif`)}>
              Récapitulatif
              <Icone nom="chevron" className="size-5 text-text" />
            </Bouton>
          </>
        ) : devis.statut === 'ACCEPTE' || devis.statut === 'REFUSE' ? (
          <Bouton pleineLargeur onClick={() => navigate(`/devis/${devis.id}/retour`)}>
            Voir le suivi
          </Bouton>
        ) : archive || !derniere ? (
          <Bouton variante="secondaire" pleineLargeur onClick={() => navigate('/devis')}>
            Retour à la liste
          </Bouton>
        ) : (
          <Bouton pleineLargeur onClick={() => navigate(`/devis/${devis.id}/apercu`)}>
            <Icone nom="oeil" className="size-5 text-text" />
            Aperçu et envoi
          </Bouton>
        )}
      </BarreActions>
    </>
  )
}

/**
 * E10 — Révision du devis (US-13, US-15, US-16, US-17). Devis manuel : pas d'audio ni de
 * transcription (DEC-033). Une fois validé, le devis est en lecture seule (RG_05) : nouvelle
 * version, duplication, archivage, puis « Aperçu et envoi » (E12, E13).
 */
export function EditionDevis() {
  return <GabaritDevis retour={() => '/devis'} contenu={(d) => <Contenu key={d.id} devis={d} />} />
}
