import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { cx } from '../../ui/classes'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useDiffere } from '../../useDiffere'
import { EnTete, Filtres } from '../composants/EnTete'
import { ACTEURS, dateHeure, decrireEntree, detailsEnClair, type EntreeJournal, jourMois } from '../libelles'
import { type FiltreActeur, useExporterJournal, useJournal } from '../requetes'

const FILTRES: Array<{ valeur: FiltreActeur | null; libelle: string }> = [
  { valeur: null, libelle: 'Tous' },
  { valeur: 'EQUIPE', libelle: 'Équipe' },
  { valeur: 'UTILISATEUR', libelle: 'Utilisateur' },
  { valeur: 'SYSTEME', libelle: 'Système' },
]

const COLONNE = 'px-5 py-3 text-left text-surtitre font-bold tracking-wider text-label uppercase'

/** Nom du fichier exporté, horodaté à la minute (heure de Paris) : « journal-administration-20261128-0942.csv ». */
export function nomExport(maintenant: Date = new Date()): string {
  const parties = new Intl.DateTimeFormat('fr-FR', {
    timeZone: 'Europe/Paris', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hourCycle: 'h23',
  }).formatToParts(maintenant)
  const p = (type: string) => parties.find((x) => x.type === type)?.value ?? ''
  return `journal-administration-${p('year')}${p('month')}${p('day')}-${p('hour')}${p('minute')}.csv`
}

function Exporter({ acteur, q }: { acteur: FiltreActeur | null; q: string }) {
  const exporter = useExporterJournal()
  const telecharger = () =>
    exporter.mutate(
      { acteur, q },
      {
      onSuccess: (fichier) => {
        const url = URL.createObjectURL(fichier)
        const lien = document.createElement('a')
        lien.href = url
        lien.download = nomExport()
        lien.click()
        URL.revokeObjectURL(url)
      },
    })
  return (
    <div className="flex flex-col gap-2">
      <button
        type="button"
        onClick={telecharger}
        disabled={exporter.isPending}
        className="flex min-h-16 w-full items-center gap-3 rounded-cta border-[1.5px] border-primary bg-surface px-4 py-3 text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus disabled:cursor-wait disabled:opacity-60"
      >
        <span className="flex size-9 shrink-0 items-center justify-center rounded-[10px] bg-bg">
          <Icone nom="export" className="size-5 text-accent" />
        </span>
        <span className="min-w-0 flex-1">
          <span className="block text-corps font-bold">{exporter.isPending ? 'Export…' : 'Exporter le journal'}</span>
          <span className="block text-meta text-secondary">CSV horodaté, pour audit{acteur ? ` · filtre « ${ACTEURS[acteur]} »` : ''}</span>
        </span>
        <Icone nom="chevron" className="size-5 text-secondary" />
      </button>
      {exporter.isError && <Alerte ton="erreur">{exporter.error.message}</Alerte>}
    </div>
  )
}

function Detail({ entree }: { entree: EntreeJournal }) {
  const { titre } = decrireEntree(entree)
  const details = detailsEnClair(entree)
  return (
    <>
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <h2 className="text-section font-bold">{titre}</h2>
          <p className="text-libelle font-medium text-secondary">
            {entree.nom_commercial ?? 'Entreprise sans nom'} · {dateHeure(entree.horodatage)}
          </p>
        </div>
        <Badge ton="neutre">{ACTEURS[entree.acteur_type] ?? entree.acteur_type}</Badge>
      </div>
      <div className="flex gap-3 rounded-field bg-bg px-4 py-3">
        <Icone nom="bulle" className="mt-0.5 size-5 shrink-0 text-secondary" />
        <div className="min-w-0">
          <p className="text-meta font-semibold text-label">Détails de l’entrée</p>
          <p className="text-corps font-bold break-words">{details ?? 'Aucun détail'}</p>
          {entree.acteur && <p className="text-meta text-secondary">Par {entree.acteur}</p>}
        </div>
      </div>
      <p className="flex items-center gap-2 text-corps font-bold">
        <Icone nom="cadenas" className="size-4 text-secondary" />
        Entrée non modifiable
      </p>
    </>
  )
}

/** B03 — Journal d'administration : actions de l'équipe, du système et des artisans, en lecture seule. */
export function Journal() {
  const [params, setParams] = useSearchParams()
  const [acteur, setActeur] = useState<FiltreActeur | null>(null)
  const [recherche, setRecherche] = useState('')
  const q = useDiffere(recherche.trim())
  const journal = useJournal(acteur, q)
  const entrees = journal.data?.pages.flat() ?? []
  const idChoisi = params.get('entree')
  const choisie = entrees.find((x) => x.id === idChoisi) ?? entrees[0]
  const choisir = (id: string) => setParams({ entree: id }, { replace: true })

  return (
    <div className="flex flex-col gap-6">
      <EnTete
        titre="Journal d’administration"
        sousTitre="Actions de l’équipe et du système sur les comptes pilotes · non modifiable"
        recherche={
          <ChampRecherche
            libelle="Rechercher dans le journal"
            placeholder="Rechercher une action, un pilote…"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
          />
        }
      />
      <div className="flex items-start gap-5">
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <Filtres libelle="Filtrer par acteur" options={FILTRES} valeur={acteur} onChange={setActeur} />
          {journal.isPending && <Chargement />}
          {journal.isError && <EchecChargement message={journal.error.message} onReessayer={() => void journal.refetch()} />}
          {journal.isSuccess && entrees.length === 0 && (
            <p className="rounded-card border border-border bg-surface px-5 py-8 text-center text-corps font-medium text-secondary">Aucune entrée.</p>
          )}
          {entrees.length > 0 && (
            <div className="overflow-hidden rounded-card border border-border bg-surface">
              <table className="w-full border-collapse">
                <thead className="border-b border-border">
                  <tr>
                    <th scope="col" className={COLONNE}>Action</th>
                    <th scope="col" className={COLONNE}>Pilote</th>
                    <th scope="col" className={cx(COLONNE, 'text-right')}>Acteur</th>
                    <th scope="col" className={COLONNE}>Type</th>
                    <th scope="col" className={COLONNE}>Date</th>
                  </tr>
                </thead>
                <tbody>
                  {entrees.map((x) => {
                    const actif = x.id === choisie?.id
                    const { titre, detail } = decrireEntree(x)
                    return (
                      <tr
                        key={x.id}
                        onClick={() => choisir(x.id)}
                        aria-selected={actif}
                        className={cx('cursor-pointer border-b border-border last:border-b-0', actif ? 'bg-primary-soft shadow-[inset_4px_0_0_var(--rudder-primary)]' : 'hover:bg-bg')}
                      >
                        <td className="px-5 py-3">
                          <button
                            type="button"
                            onClick={() => choisir(x.id)}
                            aria-current={actif || undefined}
                            className="text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
                          >
                            <span className="block text-[15px] font-bold">{titre}</span>
                            {detail && <span className="block text-meta text-secondary">{detail}</span>}
                          </button>
                        </td>
                        <td className="px-5 py-3 text-corps font-medium text-secondary">{x.nom_commercial ?? 'Entreprise sans nom'}</td>
                        <td className="px-5 py-3 text-right text-corps font-bold">{x.acteur ?? '—'}</td>
                        <td className="px-5 py-3">
                          <Badge ton="neutre">{ACTEURS[x.acteur_type] ?? x.acteur_type}</Badge>
                        </td>
                        <td className="px-5 py-3 text-corps font-medium text-secondary">{jourMois(x.horodatage)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
          {journal.hasNextPage && (
            <Bouton variante="secondaire" className="self-center" enCours={journal.isFetchingNextPage} onClick={() => void journal.fetchNextPage()}>
              Afficher plus
            </Bouton>
          )}
        </div>
        <section aria-label="Entrée du journal" className="sticky top-6 flex w-[408px] shrink-0 flex-col gap-5 rounded-card border border-border bg-surface p-5">
          {choisie ? <Detail entree={choisie} /> : <p className="text-corps font-medium text-secondary">Aucune entrée choisie.</p>}
          <Exporter acteur={acteur} q={q} />
        </section>
      </div>
    </div>
  )
}
