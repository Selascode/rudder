import { useState } from 'react'
import { messageErreur } from '../../api/erreurs'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { ChampTexte } from '../../ui/ChampTexte'
import { cx } from '../../ui/classes'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone, type NomIcone } from '../../ui/Icone'
import { ZoneTexte } from '../../ui/ZoneTexte'
import { contact, dateHeure, dateLongue, decimalFr, duree, pourcentage, STATUTS } from '../libelles'
import {
  type MetriquesPilote,
  type PiloteDetail,
  type SignalementIA,
  useChangerAbonnement,
  useCloturerPilote,
  useContacterPilote,
  useMetriques,
  usePilote,
  useRenvoyerInvitation,
  useSignalementsPilote,
} from '../requetes'

type Jalon = { libelle: string; etat: 'fait' | 'a-venir' | 'arret' }

/** Frise Créé – Onboardé – Actif, puis Suspendu ou Clôturé (B01). « Onboardé » : mot de passe choisi. */
export function jalons(p: Pick<PiloteDetail, 'en_attente_activation' | 'statut_abonnement'>): Jalon[] {
  const active = !p.en_attente_activation
  const frise: Jalon[] = [
    { libelle: 'Créé', etat: 'fait' },
    { libelle: 'Onboardé', etat: active ? 'fait' : 'a-venir' },
    { libelle: 'Actif', etat: active ? 'fait' : 'a-venir' },
  ]
  if (p.statut_abonnement === 'SUSPENDU') frise.push({ libelle: 'Suspendu', etat: 'arret' })
  if (p.statut_abonnement === 'CLOTURE') frise.push({ libelle: 'Clôturé', etat: 'arret' })
  return frise
}

/** Segment entre deux jalons : vert si le premier est fait et le second atteint. */
const relie = (a: Jalon | undefined, b: Jalon | undefined) => a?.etat === 'fait' && b !== undefined && b.etat !== 'a-venir'

function Frise({ pilote }: { pilote: PiloteDetail }) {
  const frise = jalons(pilote)
  return (
    <ol aria-label="Étapes du compte" className="flex items-start">
      {frise.map((j, i) => (
        <li key={j.libelle} className="flex flex-1 flex-col items-center gap-1 first:items-start last:items-end">
          <span className="flex w-full items-center">
            {i > 0 && <span aria-hidden="true" className={cx('h-0.5 flex-1', relie(frise[i - 1], j) ? 'bg-success' : 'bg-border')} />}
            <span
              aria-hidden="true"
              className={cx(
                'flex size-5 shrink-0 items-center justify-center rounded-pill',
                j.etat === 'fait' && 'bg-success',
                j.etat === 'arret' && 'bg-error',
                j.etat === 'a-venir' && 'border-2 border-border-control bg-surface',
              )}
            >
              {j.etat !== 'a-venir' && <Icone nom={j.etat === 'fait' ? 'coche' : 'croix'} className="size-3 text-on-ink" />}
            </span>
            {i < frise.length - 1 && <span aria-hidden="true" className={cx('h-0.5 flex-1', relie(j, frise[i + 1]) ? 'bg-success' : 'bg-border')} />}
          </span>
          <span className={cx('text-meta font-semibold', j.etat === 'arret' ? 'text-error' : j.etat === 'fait' ? 'text-text' : 'text-secondary')}>
            {j.libelle}
            <span className="sr-only">{j.etat === 'fait' ? ' : fait' : j.etat === 'arret' ? ' : en cours' : ' : à venir'}</span>
          </span>
        </li>
      ))}
    </ol>
  )
}

function Indicateur({ libelle, valeur }: { libelle: string; valeur: string }) {
  return (
    <div className="rounded-field bg-bg px-3 py-2">
      <dt className="text-meta font-semibold text-label">{libelle}</dt>
      <dd className="text-corps font-bold">{valeur}</dd>
    </div>
  )
}

/** Usage sur 30 jours (US-48) : nombres, taux et durées, sans contenu de devis. */
function Usage({ m, nbPrestations }: { m: MetriquesPilote | undefined; nbPrestations: number }) {
  return (
    <section aria-labelledby="usage-30j" className="flex flex-col gap-2">
      <h3 id="usage-30j" className="text-corps font-bold">Usage (30 j)</h3>
      {m ? (
        <dl className="grid grid-cols-2 gap-2">
          <Indicateur libelle="Dictées" valeur={`${m.dictees_vocales} vocales · ${m.dictees_ecrites} écrites`} />
          <Indicateur libelle="Échecs de l’IA" valeur={`${m.dictees_en_erreur} · ${pourcentage(m.taux_erreur_ia)}`} />
          <Indicateur libelle="Devis créés · validés" valeur={`${m.devis_crees} · ${m.devis_valides}`} />
          <Indicateur libelle="Envoyés · acceptés · refusés" valeur={`${m.devis_envoyes} · ${m.devis_acceptes} · ${m.devis_refuses}`} />
          <Indicateur libelle="Corrections par devis envoyé" valeur={decimalFr(m.corrections_par_devis_envoye)} />
          <Indicateur libelle="Délai médian dictée → envoi" valeur={duree(m.delai_median_dictee_envoi_minutes)} />
          <Indicateur libelle="Catalogue" valeur={`${nbPrestations} prestation${nbPrestations > 1 ? 's' : ''}`} />
          <Indicateur libelle="Dernière activité" valeur={m.derniere_activite ? dateLongue(m.derniere_activite) : 'Aucune'} />
        </dl>
      ) : (
        <p className="text-libelle font-medium text-secondary">Indicateurs indisponibles pour ce pilote.</p>
      )}
    </section>
  )
}

function CarteAction({ icone, titre, sousTitre, onClick, enAvant = false, danger = false }: {
  icone: NomIcone
  titre: string
  sousTitre: string
  onClick: () => void
  enAvant?: boolean
  danger?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={cx(
        'flex min-h-16 w-full items-center gap-3 rounded-cta border-[1.5px] bg-surface px-4 py-3 text-left',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
        enAvant ? 'border-primary' : 'border-border',
      )}
    >
      <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-bg">
        <Icone nom={icone} className={cx('size-5', danger ? 'text-error' : 'text-accent')} />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-corps font-bold">{titre}</span>
        <span className="block text-meta text-secondary">{sousTitre}</span>
      </span>
      <Icone nom="chevron" className="size-5 text-secondary" />
    </button>
  )
}

/** Suspendre ou réactiver (US-49), avec motif interne journalisé. */
function ChangerAbonnement({ pilote }: { pilote: PiloteDetail }) {
  const changer = useChangerAbonnement()
  const [ouvert, setOuvert] = useState(false)
  const [motif, setMotif] = useState('')
  const suspendu = pilote.statut_abonnement === 'SUSPENDU'
  const cible = suspendu ? 'ACTIF' : 'SUSPENDU'

  if (!ouvert) {
    return suspendu ? (
      <CarteAction icone="recommencer" titre="Réactiver l’abonnement" sousTitre="Statut ACTIF, accès rétabli immédiatement" enAvant onClick={() => setOuvert(true)} />
    ) : (
      <CarteAction icone="interdit" titre="Suspendre l’abonnement" sousTitre="Accès à l’application bloqué jusqu’à réactivation" danger onClick={() => setOuvert(true)} />
    )
  }
  return (
    <form
      className="flex flex-col gap-3 rounded-cta border-[1.5px] border-primary bg-surface p-4"
      onSubmit={(e) => {
        e.preventDefault()
        changer.mutate({ id: pilote.entreprise_id, statut: cible, motif: motif.trim() || null }, { onSuccess: () => setOuvert(false) })
      }}
    >
      <ZoneTexte
        libelle="Motif interne (facultatif, journalisé)"
        rows={2}
        maxLength={500}
        placeholder={suspendu ? 'Ex. Règlement reçu' : 'Ex. Facture de novembre impayée'}
        value={motif}
        onChange={(e) => setMotif(e.target.value)}
      />
      <p className="text-meta text-secondary">Aucune donnée bancaire ni contenu de devis.</p>
      {changer.isError && <Alerte ton="erreur">{messageErreur(changer.error.erreur)}</Alerte>}
      <div className="flex gap-2">
        <Bouton variante="secondaire" onClick={() => setOuvert(false)}>
          Annuler
        </Bouton>
        <Bouton type="submit" className="flex-1" enCours={changer.isPending}>
          {suspendu ? 'Réactiver' : 'Suspendre'}
        </Bouton>
      </div>
    </form>
  )
}

function CloturerPilote({ id }: { id: string }) {
  const [ouvert, setOuvert] = useState(false)
  const [motif, setMotif] = useState('')
  const cloturer = useCloturerPilote()

  if (!ouvert) {
    return (
      <CarteAction
        icone="corbeille"
        titre="Clôturer et anonymiser"
        sousTitre="Irréversible · RGPD · journalisé"
        onClick={() => {
          cloturer.reset()
          setMotif('')
          setOuvert(true)
        }}
      />
    )
  }

  const propre = motif.trim()
  return (
    <section role="alertdialog" aria-label="Clôturer et anonymiser ce pilote" className="flex flex-col gap-3 rounded-card border-[1.5px] border-error/40 bg-bg p-4">
      <p className="text-libelle font-bold text-error">
        Clôturer et anonymiser ce pilote ? Irréversible : brouillons, logos et audios sont purgés ; les devis validés restent archivés (10 ans).
      </p>
      <ZoneTexte
        libelle="Motif de clôture (obligatoire, journalisé)"
        rows={2}
        maxLength={500}
        value={motif}
        onChange={(e) => setMotif(e.target.value)}
        placeholder="Ex. : demande RGPD reçue par e-mail"
      />
      {cloturer.isError && <Alerte ton="erreur">{messageErreur(cloturer.error.erreur)}</Alerte>}
      <div className="flex gap-2">
        <Bouton variante="secondaire" onClick={() => setOuvert(false)}>
          Annuler
        </Bouton>
        <Bouton
          className="flex-1"
          disabled={propre.length < 3}
          enCours={cloturer.isPending}
          onClick={() =>
            cloturer.mutate(
              { id, motif: propre },
              {
                onSuccess: () => setOuvert(false),
              },
            )
          }
        >
          Clôturer définitivement
        </Bouton>
      </div>
    </section>
  )
}

function RenvoyerInvitation({ id }: { id: string }) {
  const renvoyer = useRenvoyerInvitation()
  return (
    <div className="flex flex-col gap-2">
      <CarteAction
        icone="enveloppe"
        titre={renvoyer.isPending ? 'Envoi…' : 'Renvoyer l’invitation'}
        sousTitre="Nouveau lien valable 72 h, le précédent est invalidé"
        onClick={() => !renvoyer.isPending && renvoyer.mutate(id)}
      />
      {renvoyer.isSuccess && <Alerte ton="succes">Invitation renvoyée à {renvoyer.data.invitation_envoyee_a}.</Alerte>}
      {renvoyer.isError && <Alerte ton="erreur">{messageErreur(renvoyer.error.erreur)}</Alerte>}
    </div>
  )
}

const LIBELLES_SIGNALEMENT: Record<string, string> = {
  TRANSCRIPTION: 'Transcription erronée',
  LIGNES: 'Lignes manquantes / en trop',
  QUANTITE: 'Quantité ou unité fausse',
  CATALOGUE: 'Prestation non reconnue',
  CLIENT_ADRESSE: 'Client ou adresse',
  AUTRE: 'Autre problème',
}

function SignalementsIA({ signalements }: { signalements: SignalementIA[] | undefined }) {
  if (!signalements || signalements.length === 0) return null
  return (
    <section aria-labelledby="signalements-ia" className="flex flex-col gap-2">
      <h3 id="signalements-ia" className="text-corps font-bold">
        Signalements IA ({signalements.length})
      </h3>
      <ul className="flex flex-col gap-2">
        {signalements.map((sig) => (
          <li key={sig.id} className="flex flex-col gap-1 rounded-field border border-border bg-bg px-3 py-2.5">
            <div className="flex items-center justify-between gap-2">
              <Badge ton="alerte">{LIBELLES_SIGNALEMENT[sig.objet] ?? sig.objet}</Badge>
              <span className="text-meta text-secondary">{dateHeure(sig.created_at)}</span>
            </div>
            {sig.commentaire && <p className="text-libelle font-medium break-words text-text">« {sig.commentaire} »</p>}
          </li>
        ))}
      </ul>
    </section>
  )
}

/** Fiche du pilote choisi dans B01 : état du compte, usage, actions de l'équipe. */
export function PanneauPilote({ id }: { id: string }) {
  const pilote = usePilote(id)
  const metriques = useMetriques()
  const signalements = useSignalementsPilote(id)
  return (
    <section aria-label="Fiche du pilote" className="sticky top-6 flex w-[408px] shrink-0 flex-col gap-5 rounded-card border border-border bg-surface p-5">
      {pilote.isPending && <Chargement />}
      {pilote.isError && <EchecChargement message={pilote.error.message} onReessayer={() => void pilote.refetch()} />}
      {pilote.data && (
        <Fiche
          pilote={pilote.data}
          m={metriques.data?.pilotes.find((m) => m.entreprise_id === id)}
          signalements={signalements.data}
        />
      )}
    </section>
  )
}

function Fiche({
  pilote: p,
  m,
  signalements,
}: {
  pilote: PiloteDetail
  m: MetriquesPilote | undefined
  signalements: SignalementIA[] | undefined
}) {
  const statut = STATUTS[p.statut_abonnement]
  const changement = p.dernier_changement_abonnement
  const cloture = p.statut_abonnement === 'CLOTURE'
  return (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-section font-bold">{p.nom_commercial ?? 'Entreprise sans nom'}</h2>
          <p className="text-libelle font-medium text-secondary">
            {contact(p)} · pilote depuis le {dateLongue(p.cree_le)}
          </p>
        </div>
        {statut && <Badge ton={statut.ton}>{statut.libelle}</Badge>}
      </div>
      <Frise pilote={p} />
      {changement?.motif && (
        <div className="flex gap-3 rounded-field bg-bg px-4 py-3">
          <Icone nom="bulle" className="mt-0.5 size-5 shrink-0 text-secondary" />
          <div className="min-w-0">
            <p className="text-meta font-semibold text-label">Motif interne (journalisé)</p>
            <p className="text-corps font-bold break-words">« {changement.motif} »</p>
            <p className="text-meta text-secondary">
              {changement.par ?? 'Équipe'} · {dateHeure(changement.le)}
            </p>
          </div>
        </div>
      )}
      <Usage m={m} nbPrestations={p.nb_prestations} />
      <SignalementsIA signalements={signalements} />
      <section aria-labelledby="et-maintenant" className="flex flex-col gap-3">
        <h3 id="et-maintenant" className="text-corps font-bold">Et maintenant ?</h3>
        {cloture ? (
          <p className="text-libelle font-medium text-secondary">Compte clôturé et anonymisé : aucune action possible.</p>
        ) : (
          <>
            <ChangerAbonnement key={p.statut_abonnement} pilote={p} />
            {p.en_attente_activation && <RenvoyerInvitation id={p.entreprise_id} />}
          </>
        )}
        {!cloture && <ContacterPilote id={p.entreprise_id} />}
        {!cloture && <CloturerPilote id={p.entreprise_id} />}
      </section>
    </>
  )
}

function ContacterPilote({ id }: { id: string }) {
  const [ouvert, setOuvert] = useState(false)
  const [objet, setObjet] = useState('')
  const [message, setMessage] = useState('')
  const [envoyeA, setEnvoyeA] = useState<string | null>(null)
  const contacter = useContacterPilote()

  const envoyer = () => {
    if (!objet.trim() || !message.trim()) return
    setEnvoyeA(null)
    contacter.mutate(
      { id, objet: objet.trim(), message: message.trim() },
      {
        onSuccess: (res) => {
          setEnvoyeA(res.destinataire)
          setObjet('')
          setMessage('')
          setOuvert(false)
        },
      },
    )
  }

  return (
    <div className="flex flex-col gap-2">
      {envoyeA && <Alerte ton="succes">E-mail envoyé à {envoyeA} (action journalisée).</Alerte>}
      {!ouvert ? (
        <button
          type="button"
          onClick={() => setOuvert(true)}
          className="flex min-h-14 w-full items-center gap-3 rounded-cta border-[1.5px] border-border-control bg-surface px-4 py-3 text-left text-text focus-visible:outline-2 focus-visible:outline-border-focus"
        >
          <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-primary-soft">
            <Icone nom="enveloppe" className="size-5 text-accent" />
          </span>
          <span className="min-w-0 flex-1">
            <span className="block text-corps font-bold">Contacter le pilote</span>
            <span className="block text-meta text-secondary">E-mail au pilote depuis le back-office</span>
          </span>
        </button>
      ) : (
        <div className="flex flex-col gap-3 rounded-card border border-border bg-bg p-4">
          <p className="text-corps font-bold">Contacter le pilote</p>
          <ChampTexte libelle="Objet" placeholder="Ex. Suivi de votre compte Rudder" value={objet} onChange={(e) => setObjet(e.target.value)} />
          <ZoneTexte libelle="Message" rows={3} placeholder="Votre message au propriétaire du compte…" value={message} onChange={(e) => setMessage(e.target.value)} />
          {contacter.isError && <Alerte ton="erreur">{messageErreur(contacter.error.erreur, 'Envoi impossible.')}</Alerte>}
          <div className="flex gap-2">
            <Bouton variante="secondaire" className="flex-1" onClick={() => setOuvert(false)} disabled={contacter.isPending}>
              Annuler
            </Bouton>
            <Bouton className="flex-1" enCours={contacter.isPending} disabled={!objet.trim() || message.trim().length < 5} onClick={envoyer}>
              Envoyer
            </Bouton>
          </div>
        </div>
      )}
    </div>
  )
}
