import { useState } from 'react'
import { Link, useSearchParams } from 'react-router'
import { BandeauLectureHorsLigne } from '../../horsLigne/SynchroHorsLigne'
import { nombreEnTexte } from '../../listes'
import { formaterEuros } from '../../montants'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { cx } from '../../ui/classes'
import { ActionEnTete, EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useDiffere } from '../../useDiffere'
import { CODES_METIER, libelleMetier, libelleType, type Metier, metierOuRien, type Prestation, uniteCourte } from '../catalogue'
import { usePagesPrestations } from '../requetes'

type Filtre = 'actives' | 'desactivees'

/** Prix à droite d'une ligne : « 45,00 € HT / m² », ou « À renseigner » si le prix est vide (RG_02). */
function Prix({ prestation }: { prestation: Prestation }) {
  const unite = uniteCourte(prestation.unite)
  return (
    <span className="shrink-0 text-right">
      {prestation.prix_unitaire_ht === null ? (
        <span className="block text-corps font-bold text-warning-text">À renseigner</span>
      ) : (
        <span className="block text-corps font-extrabold">{formaterEuros(prestation.prix_unitaire_ht)}</span>
      )}
      <span className="block text-meta text-secondary">HT / {unite}</span>
    </span>
  )
}

function Pastille({ choisie, onClick, children }: { choisie: boolean; onClick: () => void; children: string }) {
  return (
    <button
      type="button"
      aria-pressed={choisie}
      onClick={onClick}
      className={cx(
        'h-12 shrink-0 rounded-pill px-4 text-libelle font-bold focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus',
        choisie ? 'bg-ink text-on-ink' : 'border-[1.5px] border-border-control bg-surface text-text',
      )}
    >
      {children}
    </button>
  )
}

/**
 * E17 — Gérer les prestations (US-24, US-25, US-26, US-27) : recherche (désignation et
 * alias vocaux), filtres statut et métier, liste par pages de 200 (« Afficher plus »),
 * aperçu des alias vocaux et accès à la fiche.
 */
export function Prestations() {
  const [params, setParams] = useSearchParams()
  const [recherche, setRecherche] = useState(params.get('q') ?? '')
  const [filtre, setFiltre] = useState<Filtre>('actives')
  const [metier, setMetier] = useState<Metier | undefined>(() => metierOuRien(params.get('metier')))
  const q = useDiffere(recherche.trim())
  const liste = usePagesPrestations({ q, actif: filtre === 'actives', metier })
  const affichees = liste.data?.pages.flat()

  const choisirMetier = (prochain: Metier | undefined) => {
    setMetier(prochain)
    const suivant = new URLSearchParams(params)
    if (prochain) suivant.set('metier', prochain)
    else suivant.delete('metier')
    setParams(suivant, { replace: true })
  }

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Mes prestations"
        retour="/catalogue"
        action={<ActionEnTete vers="/catalogue/prestations/nouvelle">Nouvelle</ActionEnTete>}
        sousTitre={affichees === undefined ? '…' : nombreEnTexte(affichees.length, filtre === 'actives' ? 'prestation active' : 'prestation désactivée', filtre === 'actives' ? 'prestations actives' : 'prestations désactivées', liste.hasNextPage)}
      />
      <main className="flex flex-col gap-4 px-6 py-5">
        <BandeauLectureHorsLigne />
        <ChampRecherche libelle="Rechercher une prestation" placeholder="Rechercher une prestation ou un alias…" value={recherche} onChange={(e) => setRecherche(e.target.value)} />
        <div role="group" aria-label="Statut" className="-mx-6 flex gap-2 overflow-x-auto px-6 pb-1">
          <Pastille choisie={filtre === 'actives'} onClick={() => setFiltre('actives')}>Actives</Pastille>
          <Pastille choisie={filtre === 'desactivees'} onClick={() => setFiltre('desactivees')}>Désactivées</Pastille>
        </div>
        <div role="group" aria-label="Filtrer par métier" className="-mx-6 flex gap-2 overflow-x-auto px-6 pb-1">
          <Pastille choisie={metier === undefined} onClick={() => choisirMetier(undefined)}>Tous métiers</Pastille>
          {CODES_METIER.map((code) => (
            <Pastille key={code} choisie={metier === code} onClick={() => choisirMetier(metier === code ? undefined : code)}>
              {libelleMetier(code)}
            </Pastille>
          ))}
        </div>

        {liste.isPending && <Chargement libelle="Chargement des prestations…" />}
        {liste.isError && !liste.isFetchNextPageError && <EchecChargement message={liste.error.message} onReessayer={() => void liste.refetch()} />}
        {affichees && affichees.length === 0 && (
          <p className="rounded-card border border-border bg-surface p-5 text-center text-corps text-secondary">
            {q
              ? `Aucune prestation ne correspond à « ${q} ».`
              : metier
                ? `Aucune prestation pour le métier « ${libelleMetier(metier)} ».`
                : filtre === 'actives'
                  ? 'Aucune prestation : ajoutez la première avec « Nouvelle ».'
                  : 'Aucune prestation désactivée.'}
          </p>
        )}
        {affichees && affichees.length > 0 && (
          <ul aria-label="Prestations" aria-busy={liste.isFetching} className="divide-y divide-border overflow-hidden rounded-card border border-border bg-surface">
            {affichees.map((p) => (
              <li key={p.id}>
                <Link to={`/catalogue/prestations/${p.id}`} className="flex min-h-16 items-center gap-3 px-4 py-3">
                  <span className="min-w-0 flex-1">
                    <span className="block text-[15px] font-bold">{p.designation}</span>
                    <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-meta text-secondary">
                      <span>{libelleType(p.type_ligne)}</span>
                      {p.metier && <span>· {libelleMetier(p.metier)}</span>}
                      {!p.actif && <Badge ton="neutre">Désactivée</Badge>}
                    </span>
                    {p.alias.length > 0 && (
                      <span className="mt-1 flex items-center gap-1.5 text-meta text-accent">
                        <Icone nom="micro" className="size-3.5 shrink-0" />
                        <span className="truncate">{p.alias.join(' · ')}</span>
                      </span>
                    )}
                  </span>
                  <Prix prestation={p} />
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
        <p className="flex items-start gap-2.5 rounded-card border border-border bg-surface px-4 py-3 text-meta text-secondary">
          <Icone nom="micro" className="mt-0.5 size-4 shrink-0 text-accent" />
          <span>Ouvrez une prestation pour ajouter ses alias vocaux (« faïence », « cumulus », « placo »…) afin que la dictée retrouve vos prix.</span>
        </p>
      </main>
    </div>
  )
}
