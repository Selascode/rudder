import { useState } from 'react'
import { Link } from 'react-router'
import { BandeauLectureHorsLigne } from '../../horsLigne/SynchroHorsLigne'
import { nombreEnTexte } from '../../listes'
import { BandeauDictees } from '../../m2/suivi'
import { formaterEuros } from '../../montants'
import { Bouton } from '../../ui/Bouton'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { cx } from '../../ui/classes'
import { ActionEnTete, EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useDiffere } from '../../useDiffere'
import { dateCourte, type ResumeDevis } from '../devis'
import { type FiltreDevis, useCompteursDevis, usePagesDevis } from '../requetes'
import { BadgeAvenant, BadgeStatut } from './commun'

/** Filtres de D06, plus « Validés » (validés, pas encore envoyés : DEC-033). */
const FILTRES: Array<{ valeur: FiltreDevis; libelle: string }> = [
  { valeur: 'TOUS', libelle: 'Tous' },
  { valeur: 'BROUILLON', libelle: 'Brouillons' },
  { valeur: 'VALIDE', libelle: 'Validés' },
  { valeur: 'ENVOYE', libelle: 'Envoyés' },
  { valeur: 'ACCEPTE', libelle: 'Acceptés' },
  { valeur: 'REFUSE', libelle: 'Refusés' },
  { valeur: 'ARCHIVES', libelle: 'Archivés' },
]

/** « D-2026-007-V2 » validé ; « D-2026-007 · V2 en cours » pour une version pas encore validée. */
const referenceDevis = (d: ResumeDevis): string => d.numero ?? (d.numero_dossier ? `${d.numero_dossier} · V${d.numero_version} en cours` : 'Brouillon')

/** Date la plus parlante : réponse du client, envoi, validation, sinon création. */
const dateUtile = (d: ResumeDevis): string => dateCourte(d.archive_le ?? d.reponse_client_le ?? d.envoye_le ?? d.valide_le ?? d.created_at)

/**
 * Liste des devis (D06 en version mobile, US-33) : dernière version de chaque dossier,
 * recherche (numéro, client, objet), filtres par statut, pages de 200 (« Afficher plus »).
 * Indicateurs (en cours, taux d'acceptation) : « Bientôt ».
 */
export function ListeDevis() {
  const [recherche, setRecherche] = useState('')
  const [filtre, setFiltre] = useState<FiltreDevis>('TOUS')
  const q = useDiffere(recherche.trim())
  const liste = usePagesDevis({ q, filtre })
  const compteurs = useCompteursDevis(true).data
  const affiches = liste.data?.pages.flat()
  const taux = compteurs?.taux_acceptation != null ? `${compteurs.taux_acceptation.replace('.', ',')} %` : '—'

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Devis"
        retour="/accueil"
        action={<ActionEnTete vers="/devis/nouveau">Nouveau</ActionEnTete>}
        sousTitre={affiches === undefined ? '…' : nombreEnTexte(affiches.length, 'devis', 'devis', liste.hasNextPage)}
      />
      <main className="flex flex-col gap-4 px-6 py-5">
        <BandeauLectureHorsLigne />
        <BandeauDictees />
        <ChampRecherche libelle="Rechercher un devis" placeholder="Rechercher un client, un devis…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
        <div role="group" aria-label="Filtres" className="-mx-6 flex gap-2 overflow-x-auto px-6 pb-1">
          {FILTRES.map((f) => (
            <button
              key={f.valeur}
              type="button"
              aria-pressed={filtre === f.valeur}
              onClick={() => setFiltre(f.valeur)}
              className={cx(
                'h-12 shrink-0 rounded-pill px-4 text-libelle font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
                filtre === f.valeur ? 'bg-ink text-on-ink' : 'border-[1.5px] border-border-control bg-surface text-text',
              )}
            >
              {f.libelle}
            </button>
          ))}
        </div>
        <section aria-label="Indicateurs d’activité" className="grid grid-cols-3 gap-2">
          <div className="rounded-card border border-border bg-surface p-3">
            <p className="text-meta font-semibold text-label">En cours</p>
            <p className="mt-1 text-section font-extrabold text-text">
              {compteurs?.dossiers_en_cours != null ? compteurs.dossiers_en_cours : '—'}
            </p>
          </div>
          <div className="rounded-card border border-border bg-surface p-3">
            <p className="text-meta font-semibold text-label">Ce mois TTC</p>
            <p className="mt-1 truncate text-section font-extrabold text-text">
              {compteurs?.chiffre_du_mois_ttc != null ? formaterEuros(compteurs.chiffre_du_mois_ttc) : '—'}
            </p>
          </div>
          <div className="rounded-card border border-border bg-surface p-3">
            <p className="text-meta font-semibold text-label">Acceptation</p>
            <p className="mt-1 text-section font-extrabold text-text">{taux}</p>
          </div>
        </section>

        {liste.isPending && <Chargement libelle="Chargement des devis…" />}
        {liste.isError && !liste.isFetchNextPageError && <EchecChargement message={liste.error.message} onReessayer={() => void liste.refetch()} />}
        {affiches && affiches.length === 0 && (
          <p className="rounded-card border border-border bg-surface p-5 text-center text-corps text-secondary">
            {q ? `Aucun devis ne contient « ${q} ».` : filtre === 'TOUS' ? 'Aucun devis : créez le premier avec « Nouveau ».' : 'Aucun devis dans cette catégorie.'}
          </p>
        )}
        {affiches && affiches.length > 0 && (
          <ul aria-label="Devis" aria-busy={liste.isFetching} className="divide-y divide-border overflow-hidden rounded-card border border-border bg-surface">
            {affiches.map((d) => (
              <li key={d.id}>
                <Link to={`/devis/${d.id}`} className="flex min-h-16 items-center gap-3 px-4 py-3">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-bold break-words">{d.objet ?? 'Devis sans titre'}</span>
                    <span className="block text-meta text-secondary">
                      {[referenceDevis(d), d.client_nom ?? 'Client à choisir'].join(' · ')}
                    </span>
                    <span className="mt-1 flex flex-wrap items-center gap-2">
                      <BadgeStatut devis={d} />
                      {d.type_devis === 'AVENANT' && <BadgeAvenant />}
                      <span className="text-meta text-secondary">{dateUtile(d)}</span>
                    </span>
                  </span>
                  <span className="shrink-0 text-right">
                    <span className="block text-corps font-extrabold">{formaterEuros(d.total_ttc)}</span>
                    <span className="block text-meta text-secondary">TTC</span>
                  </span>
                  <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
                </Link>
              </li>
            ))}
          </ul>
        )}
        {liste.hasNextPage && (
          <Bouton variante="secondaire" pleineLargeur enCours={liste.isFetchingNextPage} onClick={() => void liste.fetchNextPage()}>
            Afficher plus
          </Bouton>
        )}
        {liste.isFetchNextPageError && <EchecChargement message={liste.error.message} onReessayer={() => void liste.fetchNextPage()} />}
      </main>
    </div>
  )
}
