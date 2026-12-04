import { useState } from 'react'
import { useSearchParams } from 'react-router'
import { Badge } from '../../ui/Badge'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { cx } from '../../ui/classes'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { useDiffere } from '../../useDiffere'
import { EnTete, Filtres } from '../composants/EnTete'
import { contact, moisAnnee, siretLisible, STATUTS } from '../libelles'
import { type FiltreStatut, type PiloteResume, usePilotes } from '../requetes'
import { PanneauPilote } from './PanneauPilote'

const FILTRES: Array<{ valeur: FiltreStatut | null; libelle: string }> = [
  { valeur: null, libelle: 'Tous' },
  { valeur: 'ACTIF', libelle: 'Actifs' },
  { valeur: 'SUSPENDU', libelle: 'Suspendus' },
  { valeur: 'CLOTURE', libelle: 'Clôturés' },
]

const pluriel = (n: number, mot: string, motPluriel = `${mot}s`) => `${n} ${n > 1 ? motPluriel : mot}`

/** « 6 pilotes · 4 actifs · 1 suspendu · 1 clôturé », compté sur la liste complète. */
export function compteurs(pilotes: PiloteResume[]): string {
  const n = (statut: string) => pilotes.filter((p) => p.statut_abonnement === statut).length
  return [
    pluriel(pilotes.length, 'pilote'),
    pluriel(n('ACTIF'), 'actif'),
    pluriel(n('SUSPENDU'), 'suspendu'),
    pluriel(n('CLOTURE'), 'clôturé'),
  ].join(' · ')
}

const COLONNE = 'px-5 py-3 text-left text-surtitre font-bold tracking-wider text-label uppercase'

/** B01 — Pilotes (US-47 à US-49) : liste, filtres, recherche et fiche du pilote choisi. */
export function Pilotes() {
  const [params, setParams] = useSearchParams()
  const [statut, setStatut] = useState<FiltreStatut | null>(null)
  const [saisie, setSaisie] = useState('')
  const recherche = useDiffere(saisie.trim())
  const tous = usePilotes(null, '')
  const liste = usePilotes(statut, recherche)
  const pilotes = liste.data ?? []
  const choisi = params.get('pilote') ?? pilotes[0]?.entreprise_id ?? null
  const choisir = (id: string) => setParams({ pilote: id }, { replace: true })

  return (
    <div className="flex flex-col gap-6">
      <EnTete
        titre="Pilotes"
        sousTitre={tous.data ? compteurs(tous.data) : undefined}
        recherche={
          <ChampRecherche
            libelle="Rechercher un pilote"
            placeholder="Rechercher un pilote, un SIRET…"
            value={saisie}
            maxLength={100}
            onChange={(e) => setSaisie(e.target.value)}
          />
        }
      />
      <div className="flex items-start gap-5">
        <div className="flex min-w-0 flex-1 flex-col gap-4">
          <Filtres libelle="Filtrer par abonnement" options={FILTRES} valeur={statut} onChange={setStatut} />
          {liste.isPending && <Chargement />}
          {liste.isError && <EchecChargement message={liste.error.message} onReessayer={() => void liste.refetch()} />}
          {liste.isSuccess && pilotes.length === 0 && (
            <p className="rounded-card border border-border bg-surface px-5 py-8 text-center text-corps font-medium text-secondary">
              {recherche || statut ? 'Aucun pilote ne correspond.' : 'Aucun pilote pour l’instant : créez le premier avec « Nouveau pilote ».'}
            </p>
          )}
          {pilotes.length > 0 && (
            <div className="overflow-hidden rounded-card border border-border bg-surface">
              <table className="w-full border-collapse">
                <thead className="border-b border-border">
                  <tr>
                    <th scope="col" className={COLONNE}>Entreprise</th>
                    <th scope="col" className={COLONNE}>Contact</th>
                    <th scope="col" className={cx(COLONNE, 'text-right')}>Devis (30 j)</th>
                    <th scope="col" className={COLONNE}>Abonnement</th>
                    <th scope="col" className={COLONNE}>Depuis</th>
                  </tr>
                </thead>
                <tbody>
                  {pilotes.map((p) => {
                    const actif = p.entreprise_id === choisi
                    const statutPilote = STATUTS[p.statut_abonnement]
                    return (
                      <tr
                        key={p.entreprise_id}
                        onClick={() => choisir(p.entreprise_id)}
                        aria-selected={actif}
                        className={cx('cursor-pointer border-b border-border last:border-b-0', actif ? 'bg-primary-soft shadow-[inset_4px_0_0_var(--rudder-primary)]' : 'hover:bg-bg')}
                      >
                        <td className="px-5 py-3">
                          <button
                            type="button"
                            onClick={() => choisir(p.entreprise_id)}
                            aria-current={actif || undefined}
                            className="text-left focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-border-focus"
                          >
                            <span className={cx('block text-[15px] font-bold', !p.nom_commercial && 'text-secondary')}>{p.nom_commercial ?? 'Entreprise sans nom'}</span>
                            <span className="block text-meta text-secondary">{p.siret ? `SIRET ${siretLisible(p.siret)}` : 'SIRET à renseigner'}</span>
                          </button>
                        </td>
                        <td className="px-5 py-3 text-corps font-medium text-secondary">
                          <span className="block">{contact(p)}</span>
                          {p.en_attente_activation && p.statut_abonnement !== 'CLOTURE' && <span className="block text-meta text-warning-text">Invitation en attente</span>}
                        </td>
                        <td className="px-5 py-3 text-right text-[15px] font-bold">{p.devis_30j}</td>
                        <td className="px-5 py-3">{statutPilote ? <Badge ton={statutPilote.ton}>{statutPilote.libelle}</Badge> : <Badge ton="neutre">{p.statut_abonnement}</Badge>}</td>
                        <td className="px-5 py-3 text-corps font-medium text-secondary">{moisAnnee(p.cree_le)}</td>
                      </tr>
                    )
                  })}
                </tbody>
              </table>
            </div>
          )}
        </div>
        {choisi && <PanneauPilote key={choisi} id={choisi} />}
      </div>
    </div>
  )
}
