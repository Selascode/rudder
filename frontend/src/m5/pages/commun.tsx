import { type ReactNode, useState } from 'react'
import { useParams } from 'react-router'
import { BandeauLectureHorsLigne } from '../../horsLigne/SynchroHorsLigne'
import { formaterEuros } from '../../montants'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { cx } from '../../ui/classes'
import { EnTeteCompact } from '../../ui/EnTeteCompact'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone, type NomIcone } from '../../ui/Icone'
import { type Devis, estNul, libelleStatut, libelleTaux, numeroDevis, sansZerosInutiles, titreDevis } from '../devis'
import { useDevis } from '../requetes'

/** Pastille de statut d'un devis (D06) : couleurs des états de la charte. */
export function BadgeStatut({ devis }: { devis: Pick<Devis, 'statut' | 'archive_le'> }) {
  const ton = devis.archive_le
    ? 'neutre'
    : ({ BROUILLON: 'neutre', A_VALIDER: 'alerte', VALIDE: 'accent', ENVOYE: 'alerte', ACCEPTE: 'succes', REFUSE: 'erreur' } as const)[devis.statut]
  return <Badge ton={ton}>{libelleStatut(devis)}</Badge>
}

export function BadgeAvenant() {
  return <Badge ton="accent">Avenant</Badge>
}

/** En-tête d'un devis (E10, E10 bis, E11) : titre « objet — client », statut et numéro. */
export function EnTeteDevis({ devis, retour, statut, action }: { devis: Devis; retour: string; statut?: string; action?: ReactNode }) {
  return <EnTeteCompact titre={titreDevis(devis)} statut={statut ?? `${libelleStatut(devis)} · ${numeroDevis(devis)}`} retour={retour} action={action} />
}

/**
 * Écran d'un devis : chargement et erreur avec un en-tête provisoire, puis `contenu` (en-tête
 * compris, via EnTeteDevis) une fois le devis chargé.
 */
export function GabaritDevis({ retour, contenu }: { retour: (id: string) => string; contenu: (devis: Devis) => ReactNode }) {
  const { id = '' } = useParams()
  const devis = useDevis(id)
  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <BandeauLectureHorsLigne />
      {devis.data ? (
        contenu(devis.data)
      ) : (
        <>
          <EnTeteCompact titre="Devis" statut="Chargement…" retour={retour(id)} />
          <main className="px-6 pt-5">
            {devis.isPending && <Chargement libelle="Chargement du devis…" />}
            {devis.isError && <EchecChargement message={devis.error.message} onReessayer={() => void devis.refetch()} />}
          </main>
        </>
      )}
    </div>
  )
}

function LigneTotal({ libelle, montant, fort = false }: { libelle: string; montant: string; fort?: boolean }) {
  return (
    <div className={cx('flex items-baseline justify-between gap-3', fort ? 'text-text' : 'text-label')}>
      <span className={fort ? 'text-[17px] font-bold' : 'text-libelle font-medium'}>{libelle}</span>
      <span className={fort ? 'text-[17px] font-extrabold' : 'text-libelle font-semibold'}>{montant}</span>
    </div>
  )
}

/**
 * Totaux du devis (E11) : tous calculés par le serveur (RG_03, DEC-030), TVA par taux.
 * En franchise, la TVA à 0 % porte la mention de l'art. 293 B (RG_07).
 */
export function Totaux({ devis, franchise, children }: { devis: Devis; franchise: boolean; children?: ReactNode }) {
  const remise = !estNul(devis.remise_globale_ht)
  return (
    <Carte>
      {remise && (
        <>
          <LigneTotal libelle="Sous-total HT" montant={formaterEuros(devis.sous_total_ht)} />
          <LigneTotal libelle="Remise globale" montant={`− ${formaterEuros(devis.remise_globale_ht)}`} />
        </>
      )}
      <LigneTotal fort libelle="Total HT" montant={formaterEuros(devis.total_ht)} />
      <div className="flex flex-col gap-2 border-y border-border py-3">
        {franchise ? (
          <p className="text-libelle font-medium text-label">TVA non applicable, art. 293 B du CGI</p>
        ) : devis.totaux_tva.length === 0 ? (
          <LigneTotal libelle="TVA" montant={formaterEuros('0')} />
        ) : (
          devis.totaux_tva.map((t) => (
            <LigneTotal key={t.taux_tva} libelle={`TVA ${libelleTaux(t.taux_tva)} sur ${formaterEuros(t.base_ht)}`} montant={formaterEuros(t.montant_tva)} />
          ))
        )}
      </div>
      <div className="flex items-baseline justify-between gap-3">
        <span className="text-[17px] font-bold">Total TTC</span>
        <span className="text-[26px] leading-none font-extrabold">{formaterEuros(devis.total_ttc)}</span>
      </div>
      {children}
      {devis.lignes
        .filter((l) => l.prix_a_renseigner)
        .map((l) => (
          <p key={l.id} className="flex items-center gap-2 text-meta font-semibold text-warning-text">
            <span aria-hidden="true" className="size-1.5 shrink-0 rounded-full bg-warning" />
            {l.designation} non compté : prix manquant
          </p>
        ))}
    </Carte>
  )
}

/** Remise affichée sans zéros inutiles : « 10 % » ou « 50,00 € » (formulaire de remise). */
export const valeurRemiseSaisie = (valeur: string | undefined): string => (valeur ? sansZerosInutiles(valeur).replace('.', ',') : '')

export interface EntreeMenu {
  libelle: string
  icone: NomIcone
  onClick: () => void
  danger?: boolean
}

/** Menu ⋮ de l'en-tête (E10) : bouton 48 px, liste d'actions sous l'en-tête. */
export function MenuActions({ entrees }: { entrees: EntreeMenu[] }) {
  const [ouvert, setOuvert] = useState(false)
  if (entrees.length === 0) return <span className="size-12 shrink-0" aria-hidden="true" />
  return (
    <div className="relative shrink-0">
      <button
        type="button"
        aria-label="Plus d’actions"
        aria-haspopup="menu"
        aria-expanded={ouvert}
        onClick={() => setOuvert((o) => !o)}
        className="flex size-12 items-center justify-center rounded-field bg-on-ink-surface focus-visible:outline-2 focus-visible:outline-border-focus"
      >
        <Icone nom="options" className="size-6 text-on-ink" />
      </button>
      {ouvert && (
        <ul role="menu" aria-label="Actions du devis" className="absolute top-14 right-0 z-20 w-64 overflow-hidden rounded-card border border-border bg-surface py-1 text-text shadow-[0_8px_24px_rgb(23_36_58/0.16)]">
          {entrees.map((e) => (
            <li key={e.libelle} role="none">
              <button
                type="button"
                role="menuitem"
                onClick={() => {
                  setOuvert(false)
                  e.onClick()
                }}
                className={cx('flex h-12 w-full items-center gap-3 px-4 text-left text-corps font-semibold', e.danger && 'text-error')}
              >
                <Icone nom={e.icone} className={cx('size-5', e.danger ? 'text-error' : 'text-accent')} />
                {e.libelle}
              </button>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

/** Confirmation d'une action définitive (supprimer, archiver) : rien ne part sans ce second geste. */
export function Confirmation({ message, libelle, enCours, onConfirmer, onAnnuler }: {
  message: string
  libelle: string
  enCours: boolean
  onConfirmer: () => void
  onAnnuler: () => void
}) {
  return (
    <section role="alertdialog" aria-label={libelle} className="flex flex-col gap-3 rounded-card border-[1.5px] border-error bg-surface p-5">
      <p className="text-corps font-semibold">{message}</p>
      <div className="flex gap-3">
        <Bouton variante="secondaire" onClick={onAnnuler}>
          Annuler
        </Bouton>
        <Bouton className="flex-1 bg-error! text-surface! shadow-none!" enCours={enCours} onClick={onConfirmer}>
          {libelle}
        </Bouton>
      </div>
    </section>
  )
}

/** Choix sélectionnable d'une liste (E30, E10 bis) : contour menthe une fois choisi, 64 px. */
export function Choix({ choisi, role, onClick, icone, titre, sousTitre }: {
  choisi: boolean
  role: 'radio' | 'checkbox'
  onClick: () => void
  icone: NomIcone
  titre: string
  sousTitre?: ReactNode
}) {
  return (
    <button
      type="button"
      role={role}
      aria-checked={choisi}
      onClick={onClick}
      className={cx(
        'flex min-h-16 w-full items-center gap-3 rounded-cta border-[1.5px] px-4 py-3 text-left',
        'focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
        choisi ? 'border-primary bg-primary-soft' : 'border-border-control bg-surface',
      )}
    >
      <Icone nom={icone} className="size-5 shrink-0 text-accent" />
      <span className="min-w-0 flex-1">
        <span className="block text-corps font-bold break-words">{titre}</span>
        {sousTitre && <span className="block text-meta text-secondary">{sousTitre}</span>}
      </span>
      <span
        aria-hidden="true"
        className={cx('flex size-6 shrink-0 items-center justify-center rounded-full border-2', choisi ? 'border-primary' : 'border-border-control')}
      >
        {choisi && <span className="size-3 rounded-full bg-primary" />}
      </span>
    </button>
  )
}

/** Prochaine étape (E15 bis « Et maintenant ? », E10 validé) : ligne d'action 64 px. */
export function ActionSuite({ icone, titre, sousTitre, onClick, mise, enCours = false }: { icone: NomIcone; titre: string; sousTitre: string; onClick: () => void; mise?: boolean; enCours?: boolean }) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={enCours}
      aria-busy={enCours || undefined}
      className={cx(
        'flex min-h-16 w-full items-center gap-3 rounded-cta border-[1.5px] px-4 py-3 text-left disabled:opacity-50',
        mise ? 'border-primary bg-primary-soft' : 'border-border bg-surface',
      )}
    >
      <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-surface">
        <Icone nom={icone} className="size-5 text-accent" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="block text-corps font-bold">{titre}</span>
        <span className="block text-meta text-secondary">{sousTitre}</span>
      </span>
      <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
    </button>
  )
}
