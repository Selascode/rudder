import { type ChangeEvent, type ReactNode, useEffect, useId, useState } from 'react'
import { Link, useNavigate, useParams } from 'react-router'
import { messageErreur } from '../../api/erreurs'
import { BandeauLectureHorsLigne } from '../../horsLigne/SynchroHorsLigne'
import { formaterEuros } from '../../montants'
import { dateCourte, STATUTS } from '../../m5/devis'
import { LIBELLES_STATUT, LIBELLES_TYPE } from '../../m10/libelles'
import type { StatutFacture, TypeFacture } from '../../m10/requetes'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { BarreActions } from '../../ui/BarreActions'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { ChampSelection } from '../../ui/ChampSelection'
import { cx } from '../../ui/classes'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { type DestinationItineraire, FenetreItineraire } from '../../ui/FenetreItineraire'
import { Icone, type NomIcone } from '../../ui/Icone'
import { type FicheClient as Fiche, libelleTypeClient, type PieceDossier } from '../clients'
import {
  type DossierClientComplet,
  useAjouterNote,
  useAjouterPhoto,
  useClient,
  useDossierClientComplet,
  usePhotoBlob,
  useSupprimerPiece,
} from '../requetes'
import { Avatar } from './Clients'

const PHOTO_TYPES = ['image/png', 'image/jpeg']
const PHOTO_TAILLE_MAX = 5 * 1024 * 1024

const moisAnnee = (iso: string) => new Date(iso).toLocaleDateString('fr-FR', { month: 'short', year: 'numeric', timeZone: 'Europe/Paris' })

function tonStatut(statut: string): 'accent' | 'succes' | 'neutre' | 'alerte' | 'erreur' {
  if (statut === 'ACCEPTE') return 'succes'
  if (statut === 'REFUSE') return 'erreur'
  if (statut === 'A_VALIDER') return 'alerte'
  if (statut === 'VALIDE' || statut === 'ENVOYE') return 'accent'
  return 'neutre'
}

function libelleStatutSimple(statut: string): string {
  return Object.hasOwn(STATUTS, statut) ? STATUTS[statut as keyof typeof STATUTS] : statut
}

/** Raccourci « Appeler » / « E-mail » : lien natif si la coordonnée existe, sinon tuile inactive. */
function Raccourci({ icone, libelle, href, absent }: { icone: NomIcone; libelle: string; href: string | null; absent: string }) {
  const contenu = (
    <>
      <Icone nom={icone} className="size-5 text-accent" />
      {libelle}
    </>
  )
  const classes = 'flex h-20 flex-col items-center justify-center gap-1 rounded-cta border-[1.5px] text-libelle font-bold'
  return href ? (
    <a href={href} className={`${classes} border-border-control bg-surface text-text`}>
      {contenu}
    </a>
  ) : (
    <span aria-disabled="true" title={absent} className={`${classes} border-border bg-bg text-secondary opacity-90`}>
      {contenu}
      <span className="sr-only"> ({absent})</span>
    </span>
  )
}

function Ligne({ libelle, children }: { libelle: string; children: ReactNode }) {
  return (
    <div>
      <p className="text-meta font-semibold text-label">{libelle}</p>
      <p className="text-corps font-medium break-words">{children}</p>
    </div>
  )
}

/** Miniature authentifiée d'une photo de chantier stockée sur S3 privé (US-35). */
function MiniaturePhoto({ piece, onSupprimer, enSuppression }: { piece: PieceDossier; onSupprimer: () => void; enSuppression: boolean }) {
  const blob = usePhotoBlob(piece.id)
  const [url, setUrl] = useState<string | null>(null)

  useEffect(() => {
    if (!blob.data) return setUrl(null)
    const objet = URL.createObjectURL(blob.data)
    setUrl(objet)
    return () => URL.revokeObjectURL(objet)
  }, [blob.data])

  return (
    <li className="overflow-hidden rounded-field border border-border bg-bg">
      <div className="relative flex aspect-[4/3] items-center justify-center bg-surface">
        {url ? (
          <a href={url} target="_blank" rel="noreferrer" className="block size-full">
            <img src={url} alt={piece.chantier_libelle ? `Photo ${piece.chantier_libelle}` : 'Photo de chantier'} className="size-full object-cover" />
          </a>
        ) : (
          <Icone nom="appareilPhoto" className="size-6 text-secondary" />
        )}
      </div>
      <div className="flex items-center justify-between gap-2 px-2.5 py-2">
        <span className="min-w-0 truncate text-meta text-secondary">
          {piece.chantier_libelle ?? 'Client'} · {dateCourte(piece.created_at)}
        </span>
        <button
          type="button"
          aria-label="Supprimer la photo"
          disabled={enSuppression}
          onClick={onSupprimer}
          className="flex size-8 shrink-0 items-center justify-center rounded-field text-secondary hover:bg-border hover:text-error"
        >
          <Icone nom="corbeille" className="size-4" />
        </button>
      </div>
    </li>
  )
}

/** US-35 : ajout et consultation de photos et notes rattachées au client ou à un chantier. */
function CartePieces({ fiche }: { fiche: Fiche }) {
  const idPhoto = useId()
  const idNote = useId()
  const ajouterNote = useAjouterNote(fiche.id)
  const ajouterPhoto = useAjouterPhoto(fiche.id)
  const supprimer = useSupprimerPiece(fiche.id)
  const [texteNote, setTexteNote] = useState('')
  const [chantierId, setChantierId] = useState('')
  const [erreurLocale, setErreurLocale] = useState<string | null>(null)

  const photos = fiche.pieces.filter((p) => p.type_element === 'PHOTO')
  const notes = fiche.pieces.filter((p) => p.type_element === 'NOTE')

  const soumettreNote = () => {
    const propre = texteNote.trim()
    if (!propre) return
    setErreurLocale(null)
    ajouterNote.mutate(
      { texte_note: propre, chantier_id: chantierId || null },
      { onSuccess: () => setTexteNote('') },
    )
  }

  const choisirPhoto = (e: ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0]
    e.target.value = ''
    if (!f) return
    if (f.type && !PHOTO_TYPES.includes(f.type)) {
      setErreurLocale('Format non pris en charge : PNG ou JPG uniquement.')
      return
    }
    if (f.size > PHOTO_TAILLE_MAX) {
      setErreurLocale('Photo trop lourde : 5 Mo maximum.')
      return
    }
    setErreurLocale(null)
    ajouterPhoto.mutate({ fichier: f, chantierId: chantierId || undefined })
  }

  return (
    <Carte titre="Photos et notes de chantier">
      {fiche.chantiers.length > 0 && (
        <ChampSelection
          libelle="Rattacher au chantier (facultatif)"
          options={fiche.chantiers.map((c) => ({ valeur: c.id, libelle: c.libelle }))}
          value={chantierId}
          onChange={(e) => setChantierId(e.target.value)}
        />
      )}

      <div className="flex flex-col gap-2">
        <label htmlFor={idNote} className="text-libelle font-semibold text-text">Ajouter une note</label>
        <textarea
          id={idNote}
          rows={2}
          maxLength={2000}
          placeholder="Code d’accès, consignes, relevé de cotes…"
          value={texteNote}
          onChange={(e) => setTexteNote(e.target.value)}
          className="rounded-field border-[1.5px] border-border-control bg-surface p-3 text-corps font-medium text-text outline-none focus:border-2 focus:border-border-focus"
        />
        <div className="flex flex-wrap items-center gap-2">
          <Bouton variante="secondaire" enCours={ajouterNote.isPending} disabled={!texteNote.trim()} onClick={soumettreNote}>
            Ajouter la note
          </Bouton>
          <label
            htmlFor={idPhoto}
            className="inline-flex h-12 cursor-pointer items-center gap-2 rounded-cta border-[1.5px] border-border-control bg-surface px-4 text-libelle font-bold text-text"
          >
            <Icone nom="appareilPhoto" className="size-4 text-accent" />
            <input id={idPhoto} type="file" accept="image/png,image/jpeg" className="sr-only" disabled={ajouterPhoto.isPending} onChange={choisirPhoto} />
            {ajouterPhoto.isPending ? 'Envoi…' : 'Ajouter une photo'}
          </label>
        </div>
      </div>

      {erreurLocale && <Alerte ton="erreur">{erreurLocale}</Alerte>}
      {ajouterNote.isError && <Alerte ton="erreur">{messageErreur(ajouterNote.error.erreur)}</Alerte>}
      {ajouterPhoto.isError && <Alerte ton="erreur">{messageErreur(ajouterPhoto.error.erreur)}</Alerte>}
      {supprimer.isError && <Alerte ton="erreur">{messageErreur(supprimer.error.erreur)}</Alerte>}

      {photos.length > 0 && (
        <ul aria-label="Photos du dossier" className="grid grid-cols-2 gap-2">
          {photos.map((p) => (
            <MiniaturePhoto key={p.id} piece={p} enSuppression={supprimer.isPending} onSupprimer={() => supprimer.mutate(p.id)} />
          ))}
        </ul>
      )}

      {notes.length > 0 && (
        <ul aria-label="Notes du dossier" className="flex flex-col gap-2">
          {notes.map((n) => (
            <li key={n.id} className="flex items-start gap-2 rounded-field border border-border bg-bg p-3">
              <div className="min-w-0 flex-1">
                <p className="text-corps whitespace-pre-wrap break-words">{n.texte_note}</p>
                <p className="mt-1 text-meta text-secondary">
                  {n.chantier_libelle ? `${n.chantier_libelle} · ` : ''}{dateCourte(n.created_at)}
                </p>
              </div>
              <button
                type="button"
                aria-label="Supprimer la note"
                disabled={supprimer.isPending}
                onClick={() => supprimer.mutate(n.id)}
                className="flex size-8 shrink-0 items-center justify-center rounded-field text-secondary hover:bg-border hover:text-error"
              >
                <Icone nom="corbeille" className="size-4" />
              </button>
            </li>
          ))}
        </ul>
      )}

      {photos.length === 0 && notes.length === 0 && (
        <p className="text-meta text-secondary">Aucune photo ni note enregistrée pour ce dossier.</p>
      )}
    </Carte>
  )
}

/** US-34 : liste des devis rattachés au client dans sa fiche E19. */
function CarteDevisClient({ fiche }: { fiche: Fiche }) {
  return (
    <Carte titre="Devis du client">
      {fiche.devis.length === 0 ? (
        <p className="text-corps text-secondary">Aucun devis pour ce client pour l’instant.</p>
      ) : (
        <ul aria-label="Devis du client" className="-my-2 divide-y divide-border">
          {fiche.devis.map((d) => (
            <li key={d.id}>
              <Link to={`/devis/${d.id}`} className="flex min-h-16 items-center gap-3 py-2.5">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
                  <Icone nom="document" />
                </span>
                <span className="min-w-0 flex-1">
                  <span className="flex flex-wrap items-center gap-2">
                    <span className="text-corps font-bold">{d.numero ?? 'Brouillon'}</span>
                    <Badge ton={tonStatut(d.statut)}>{libelleStatutSimple(d.statut)}</Badge>
                  </span>
                  <span className="block truncate text-meta text-secondary">
                    {d.objet ?? 'Devis sans objet'} · {dateCourte(d.date_emission ?? d.created_at)}
                  </span>
                </span>
                {d.total_ttc !== null && (
                  <span className="shrink-0 text-right text-corps font-extrabold">{formaterEuros(d.total_ttc)}</span>
                )}
                <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Carte>
  )
}

function destinationsClient(fiche: Fiche): DestinationItineraire[] {
  const liste: DestinationItineraire[] = fiche.chantiers
    .filter((c) => Boolean(c.adresse_chantier?.trim()))
    .map((c) => ({ libelle: c.libelle, adresse: c.adresse_chantier }))
  if (fiche.adresse_facturation?.trim()) {
    const dejaPresente = liste.some((d) => d.adresse.trim().toLowerCase() === fiche.adresse_facturation!.trim().toLowerCase())
    if (!dejaPresente) {
      liste.push({ libelle: 'Adresse de facturation', adresse: fiche.adresse_facturation })
    }
  }
  return liste
}

type OngletDossier = 'TOUT' | 'DEVIS' | 'FACTURES' | 'CHANTIERS' | 'PIECES' | 'CHRONOLOGIE'

const ONGLETS_DOSSIER: Array<{ id: OngletDossier; libelle: string }> = [
  { id: 'TOUT', libelle: 'Tout voir' },
  { id: 'DEVIS', libelle: 'Devis & Avenants' },
  { id: 'FACTURES', libelle: 'Factures' },
  { id: 'CHANTIERS', libelle: 'Chantiers & Planning' },
  { id: 'PIECES', libelle: 'Photos & Notes' },
  { id: 'CHRONOLOGIE', libelle: 'Chronologie' },
]

function CarteIndicateurs({ dossier }: { dossier: DossierClientComplet }) {
  const kpi = dossier.indicateurs
  return (
    <section aria-label="Indicateurs financiers du client" className="grid grid-cols-2 gap-3 lg:grid-cols-4">
      <div className="rounded-card border border-border bg-surface p-3.5">
        <p className="text-meta font-semibold text-label">Devis acceptés TTC</p>
        <p className="mt-1 text-section font-extrabold text-text">{formaterEuros(kpi.total_devis_acceptes_ttc)}</p>
      </div>
      <div className="rounded-card border border-border bg-surface p-3.5">
        <p className="text-meta font-semibold text-label">Facturé TTC</p>
        <p className="mt-1 text-section font-extrabold text-text">{formaterEuros(kpi.total_facture_ttc)}</p>
      </div>
      <div className="rounded-card border border-border bg-surface p-3.5">
        <p className="text-meta font-semibold text-label">Encaissé TTC</p>
        <p className="mt-1 text-section font-extrabold text-success">{formaterEuros(kpi.total_encaisse_ttc)}</p>
      </div>
      <div className="rounded-card border border-border bg-surface p-3.5">
        <p className="text-meta font-semibold text-label">Reste à encaisser</p>
        <p className="mt-1 text-section font-extrabold text-text">{formaterEuros(kpi.reste_a_encaisser_ttc)}</p>
      </div>
    </section>
  )
}

function Contenu({ fiche, dossier }: { fiche: Fiche; dossier?: DossierClientComplet }) {
  const [itineraireOuvert, setItineraireOuvert] = useState(false)
  const [onglet, setOnglet] = useState<OngletDossier>('TOUT')
  const destinations = destinationsClient(fiche)
  const classesRaccourci = 'flex h-20 flex-col items-center justify-center gap-1 rounded-cta border-[1.5px] text-libelle font-bold'
  const afficher = (cible: Exclude<OngletDossier, 'TOUT'>) => onglet === 'TOUT' || onglet === cible

  return (
    <>
      <div className="grid grid-cols-3 gap-2">
        <Raccourci icone="telephone" libelle="Appeler" href={fiche.telephone ? `tel:${fiche.telephone.replace(/[^+0-9]/g, '')}` : null} absent="aucun téléphone" />
        {destinations.length > 0 ? (
          <button
            type="button"
            onClick={() => setItineraireOuvert(true)}
            className={`${classesRaccourci} border-border-control bg-surface text-text focus-visible:outline-2 focus-visible:outline-border-focus`}
          >
            <Icone nom="navigation" className="size-5 text-accent" />
            Itinéraire
          </button>
        ) : (
          <span aria-disabled="true" title="aucune adresse" className={`${classesRaccourci} border-border bg-bg text-secondary opacity-90`}>
            <Icone nom="navigation" className="size-5 text-accent" />
            Itinéraire
            <span className="sr-only"> (aucune adresse)</span>
          </span>
        )}
        <Raccourci icone="enveloppe" libelle="E-mail" href={fiche.email ? `mailto:${fiche.email}` : null} absent="aucun e-mail" />
      </div>
      {itineraireOuvert && <FenetreItineraire destinations={destinations} onFermer={() => setItineraireOuvert(false)} />}

      {dossier && <CarteIndicateurs dossier={dossier} />}

      <div role="tablist" aria-label="Sections du dossier client" className="-mx-6 flex gap-2 overflow-x-auto px-6 pb-1 lg:mx-0 lg:px-0">
        {ONGLETS_DOSSIER.map((o) => (
          <button
            key={o.id}
            type="button"
            role="tab"
            aria-selected={onglet === o.id}
            onClick={() => setOnglet(o.id)}
            className={cx(
              'h-10 shrink-0 rounded-pill px-4 text-meta font-bold focus-visible:outline-2 focus-visible:outline-border-focus',
              onglet === o.id ? 'bg-ink text-on-ink' : 'border border-border-control bg-surface text-text',
            )}
          >
            {o.libelle}
          </button>
        ))}
      </div>

      <Carte titre="Coordonnées" action={<Link to={`/clients/${fiche.id}/modifier`} className="flex h-12 items-center text-libelle font-bold text-accent">Modifier</Link>}>
        <Ligne libelle="Adresse">{fiche.adresse_facturation ?? 'Non renseignée'}</Ligne>
        <Ligne libelle="Téléphone">{fiche.telephone ?? 'Non renseigné'}</Ligne>
        <Ligne libelle="E-mail">{fiche.email ?? 'Non renseigné'}</Ligne>
        {fiche.type_client === 'PRO' && <Ligne libelle="SIRET">{fiche.siret ?? 'Non renseigné'}</Ligne>}
      </Carte>

      {afficher('CHANTIERS') && (
        <>
          <Carte titre="Chantiers" action={<Link to={`/clients/${fiche.id}/chantiers/nouveau`} className="flex h-12 items-center text-libelle font-bold text-accent">Ajouter</Link>}>
            {fiche.chantiers.length === 0 ? (
              <p className="text-corps text-secondary">Aucun chantier : ajoutez l’adresse des travaux.</p>
            ) : (
              <ul aria-label="Chantiers" className="-my-2 divide-y divide-border">
                {fiche.chantiers.map((c) => (
                  <li key={c.id}>
                    <Link to={`/clients/${fiche.id}/chantiers/${c.id}`} className="flex min-h-16 items-center gap-3 py-2">
                      <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
                        <Icone nom="repere" />
                      </span>
                      <span className="min-w-0 flex-1">
                        <span className="block text-corps font-bold">{c.libelle}</span>
                        <span className="block text-meta text-secondary">{c.adresse_chantier}</span>
                        {c.notes_acces && <span className="block text-meta text-label">{c.notes_acces}</span>}
                      </span>
                      <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
                    </Link>
                  </li>
                ))}
              </ul>
            )}
          </Carte>

          {dossier && (
            <Carte titre={`Interventions planifiées (${dossier.interventions.length})`} action={<Link to="/planning" className="flex h-12 items-center text-libelle font-bold text-accent">Planning</Link>}>
              {dossier.interventions.length === 0 ? (
                <p className="text-corps text-secondary">Aucune intervention planifiée pour ce client.</p>
              ) : (
                <ul className="-my-2 divide-y divide-border">
                  {dossier.interventions.map((i) => (
                    <li key={i.id} className="flex items-center justify-between gap-3 py-2.5">
                      <div className="min-w-0">
                        <p className="truncate text-corps font-bold">{i.titre}</p>
                        <p className="text-meta text-secondary">{dateCourte(i.date_debut)}</p>
                      </div>
                      <Badge ton="neutre">{i.statut}</Badge>
                    </li>
                  ))}
                </ul>
              )}
            </Carte>
          )}
        </>
      )}

      {afficher('PIECES') && <CartePieces fiche={fiche} />}
      {afficher('DEVIS') && <CarteDevisClient fiche={fiche} />}

      {afficher('FACTURES') && dossier && (
        <Carte
          titre={`Factures (${dossier.factures.length})`}
          action={<Link to={`/factures/nouvelle?client_id=${fiche.id}`} className="flex h-12 items-center text-libelle font-bold text-accent">Facturer</Link>}
        >
          {dossier.factures.length === 0 ? (
            <p className="text-corps text-secondary">Aucune facture pour ce client.</p>
          ) : (
            <ul className="-my-2 divide-y divide-border">
              {dossier.factures.map((fac) => (
                <li key={fac.id}>
                  <Link to={`/factures/${fac.id}`} className="flex min-h-16 items-center justify-between gap-3 py-2">
                    <span className="min-w-0">
                      <span className="block text-corps font-bold">{fac.numero ?? 'Brouillon'} · {fac.objet ?? LIBELLES_TYPE[fac.type_facture as TypeFacture]}</span>
                      <span className="block text-meta text-secondary">
                        Réglé : {formaterEuros(fac.montant_regle_ttc)}
                      </span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className="block text-corps font-extrabold">{formaterEuros(fac.total_ttc)}</span>
                      <Badge ton={LIBELLES_STATUT[fac.statut as StatutFacture].ton}>{LIBELLES_STATUT[fac.statut as StatutFacture].libelle}</Badge>
                    </span>
                  </Link>
                </li>
              ))}
            </ul>
          )}
        </Carte>
      )}

      {afficher('CHRONOLOGIE') && dossier && (
        <Carte titre="Chronologie du dossier">
          {dossier.chronologie.length === 0 ? (
            <p className="text-corps text-secondary">Aucun événement enregistré.</p>
          ) : (
            <ol className="-my-2 divide-y divide-border">
              {dossier.chronologie.map((ev, index) => (
                <li key={`${ev.reference_id}-${index}`} className="flex items-start justify-between gap-3 py-2.5">
                  <div className="min-w-0">
                    <p className="text-corps font-bold text-text">{ev.titre}</p>
                    {ev.sous_titre && <p className="text-meta text-secondary">{ev.sous_titre}</p>}
                    <p className="text-[11px] text-secondary">{dateCourte(ev.horodatage)}</p>
                  </div>
                  {ev.montant_ttc && <span className="shrink-0 text-libelle font-extrabold text-text">{formaterEuros(ev.montant_ttc)}</span>}
                </li>
              ))}
            </ol>
          )}
        </Carte>
      )}
    </>
  )
}

/**
 * E19 — Fiche client (US-15, US-34, US-35, US-36) : coordonnées, chantiers, photos et notes,
 * devis rattachés, factures, interventions, indicateurs financiers et chronologie unifiée.
 */
export function FicheClient() {
  const { id = '' } = useParams()
  const navigate = useNavigate()
  const fiche = useClient(id)
  const dossier = useDossierClientComplet(id)
  const f = fiche.data

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <header className="bg-ink px-6 pt-12 pb-7 text-on-ink">
        <div className="flex items-center justify-between">
          <Link to="/clients" aria-label="Retour" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
            <Icone nom="retour" className="size-6 text-on-ink" />
          </Link>
          {f && (
            <Link to={`/clients/${f.id}/modifier`} aria-label="Modifier le client" className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface">
              <Icone nom="crayon" className="size-5 text-on-ink" />
            </Link>
          )}
        </div>
        {f ? (
          <div className="mt-4 flex items-center gap-4">
            <Avatar nom={f.nom_ou_raison_sociale} grand />
            <div className="min-w-0">
              <h1 className="text-carte leading-tight font-extrabold break-words">{f.nom_ou_raison_sociale}</h1>
              {f.adresse_facturation && <p className="text-libelle text-on-ink-muted">{f.adresse_facturation}</p>}
              <p className="mt-1 inline-block rounded-pill bg-on-ink-surface px-2.5 py-0.5 text-meta font-semibold">
                {libelleTypeClient(f.type_client)} · client depuis {moisAnnee(f.created_at)}
              </p>
            </div>
          </div>
        ) : (
          <h1 className="mt-4 text-carte font-extrabold">Fiche client</h1>
        )}
      </header>
      <main className="flex flex-col gap-4 px-6 pt-5 pb-36">
        <BandeauLectureHorsLigne />
        {fiche.isPending && <Chargement libelle="Chargement de la fiche…" />}
        {fiche.isError && <EchecChargement message={fiche.error.message} onReessayer={() => void fiche.refetch()} />}
        {f && <Contenu fiche={f} dossier={dossier.data} />}
      </main>
      <BarreActions>
        <Bouton variante="secondaire" disabled={!f} onClick={() => navigate(`/factures/nouvelle?client_id=${id}`)}>
          Nouvelle facture
        </Bouton>
        <Bouton className="flex-1" disabled={!f} onClick={() => navigate(`/devis/catalogue?client=${id}`)}>
          Nouveau devis
        </Bouton>
      </BarreActions>
    </div>
  )
}
