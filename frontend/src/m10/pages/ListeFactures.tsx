import { useState } from 'react'
import { Link } from 'react-router'
import { formaterEuros } from '../../montants'
import { Badge } from '../../ui/Badge'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { cx } from '../../ui/classes'
import { ActionEnTete, EnTeteEcran } from '../../ui/EnTeteEcran'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { Icone } from '../../ui/Icone'
import { useDiffere } from '../../useDiffere'
import {
  type FactureResume,
  type PdpStatut,
  type StatutFacture,
  useCompteursFactures,
  useFactures,
} from '../requetes'

const FILTRES: Array<{ valeur: StatutFacture | 'TOUTES'; libelle: string }> = [
  { valeur: 'TOUTES', libelle: 'Toutes' },
  { valeur: 'BROUILLON', libelle: 'Brouillons' },
  { valeur: 'EMISE', libelle: 'Émises' },
  { valeur: 'ENVOYEE', libelle: 'Envoyées' },
  { valeur: 'PAYEE_PARTIELLEMENT', libelle: 'Partielles' },
  { valeur: 'EN_RETARD', libelle: 'En retard' },
  { valeur: 'PAYEE', libelle: 'Payées' },
]

const LIBELLES_STATUT: Record<StatutFacture, { libelle: string; ton: 'neutre' | 'accent' | 'succes' | 'alerte' | 'erreur' }> = {
  BROUILLON: { libelle: 'Brouillon', ton: 'neutre' },
  EMISE: { libelle: 'Émise', ton: 'accent' },
  ENVOYEE: { libelle: 'Envoyée', ton: 'accent' },
  PAYEE_PARTIELLEMENT: { libelle: 'Payée partiellement', ton: 'alerte' },
  PAYEE: { libelle: 'Payée', ton: 'succes' },
  EN_RETARD: { libelle: 'En retard', ton: 'erreur' },
  ANNULEE: { libelle: 'Annulée', ton: 'neutre' },
}

const LIBELLES_PDP: Record<PdpStatut, { libelle: string; ton: 'neutre' | 'accent' | 'succes' | 'alerte' | 'erreur' }> = {
  NON_TRANSMISE: { libelle: 'PDP non transmise', ton: 'neutre' },
  DEPOSEE: { libelle: 'PDP déposée', ton: 'accent' },
  ACCEPTEE_PDP: { libelle: 'PDP acceptée', ton: 'succes' },
  REJETEE_PDP: { libelle: 'PDP rejetée', ton: 'erreur' },
  ENCAISSEE: { libelle: 'PDP encaissée', ton: 'succes' },
}

const LIBELLES_TYPE: Record<FactureResume['type_facture'], string> = {
  ACOMPTE: 'Acompte',
  INTERMEDIAIRE: 'Situation',
  SOLDE: 'Solde',
  FINALE: 'Finale',
  AVOIR: 'Avoir',
}

export function ListeFactures() {
  const [recherche, setRecherche] = useState('')
  const [statut, setStatut] = useState<StatutFacture | 'TOUTES'>('TOUTES')
  const q = useDiffere(recherche.trim())
  const liste = useFactures({ q, statut: statut === 'TOUTES' ? undefined : statut })
  const compteurs = useCompteursFactures(true).data

  return (
    <div className="mx-auto min-h-dvh max-w-[480px] bg-bg md:max-w-3xl lg:max-w-5xl">
      <EnTeteEcran
        titre="Factures"
        retour="/accueil"
        action={<ActionEnTete vers="/factures/nouvelle">Nouvelle</ActionEnTete>}
        sousTitre="Facturation, Factur-X & suivi des règlements"
      />

      <main className="flex flex-col gap-4 px-6 py-5 pb-12">
        <section aria-label="Indicateurs de facturation" className="grid grid-cols-2 gap-2.5 lg:grid-cols-4">
          <div className="rounded-card border border-border bg-surface p-3.5">
            <p className="text-meta font-semibold text-label">Émises</p>
            <p className="mt-1 text-section font-extrabold text-text">{compteurs?.nb_emises ?? '—'}</p>
          </div>
          <div className="rounded-card border border-border bg-surface p-3.5">
            <p className="text-meta font-semibold text-label">En retard</p>
            <p className="mt-1 text-section font-extrabold text-error">{compteurs?.nb_en_retard ?? '—'}</p>
          </div>
          <div className="rounded-card border border-border bg-surface p-3.5">
            <p className="text-meta font-semibold text-label">Encaissé TTC</p>
            <p className="mt-1 truncate text-section font-extrabold text-success">
              {compteurs ? formaterEuros(compteurs.ca_encaisse_ttc) : '—'}
            </p>
          </div>
          <div className="rounded-card border border-border bg-surface p-3.5">
            <p className="text-meta font-semibold text-label">Reste à encaisser</p>
            <p className="mt-1 truncate text-section font-extrabold text-text">
              {compteurs ? formaterEuros(compteurs.reste_a_encaisser_ttc) : '—'}
            </p>
          </div>
        </section>

        <ChampRecherche
          libelle="Rechercher une facture"
          placeholder="Numéro F-2026-..., client ou objet…"
          value={recherche}
          onChange={(e) => setRecherche(e.target.value)}
        />

        <div role="group" aria-label="Filtrer par statut" className="-mx-6 flex gap-2 overflow-x-auto px-6 pb-1 lg:mx-0 lg:px-0">
          {FILTRES.map((f) => (
            <button
              key={f.valeur}
              type="button"
              aria-pressed={statut === f.valeur}
              onClick={() => setStatut(f.valeur)}
              className={cx(
                'h-11 shrink-0 rounded-pill px-4 text-meta font-bold focus-visible:outline-2 focus-visible:outline-border-focus',
                statut === f.valeur ? 'bg-ink text-on-ink' : 'border-[1.5px] border-border-control bg-surface text-text',
              )}
            >
              {f.libelle}
            </button>
          ))}
        </div>

        {liste.isPending && <Chargement libelle="Chargement des factures…" />}
        {liste.isError && <EchecChargement message={liste.error.message} onReessayer={() => void liste.refetch()} />}

        {liste.data && liste.data.length === 0 && (
          <p className="rounded-card border border-border bg-surface p-5 text-center text-corps text-secondary">
            Aucune facture dans cette catégorie. Créez-en une ou partez d’un devis accepté.
          </p>
        )}

        {liste.data && liste.data.length > 0 && (
          <ul aria-label="Liste des factures" className="divide-y divide-border overflow-hidden rounded-card border border-border bg-surface">
            {liste.data.map((f) => {
              const st = LIBELLES_STATUT[f.statut]
              const pdp = LIBELLES_PDP[f.pdp_statut]
              return (
                <li key={f.id}>
                  <Link to={`/factures/${f.id}`} className="flex min-h-16 items-center gap-3 px-4 py-3.5 hover:bg-bg/50">
                    <span className="min-w-0 flex-1">
                      <span className="block text-[15px] font-bold text-text break-words">
                        {f.numero ?? 'Brouillon'} · {f.objet ?? LIBELLES_TYPE[f.type_facture]}
                      </span>
                      <span className="block text-meta text-secondary">
                        {f.client_nom ?? 'Client à choisir'} · {LIBELLES_TYPE[f.type_facture]}
                      </span>
                      <span className="mt-1.5 flex flex-wrap items-center gap-1.5">
                        <Badge ton={st.ton}>{st.libelle}</Badge>
                        {f.pdp_statut !== 'NON_TRANSMISE' && <Badge ton={pdp.ton}>{pdp.libelle}</Badge>}
                      </span>
                    </span>
                    <span className="shrink-0 text-right">
                      <span className="block text-corps font-extrabold text-text">{formaterEuros(f.total_ttc)}</span>
                      <span className="block text-meta text-secondary">
                        Reste {formaterEuros(f.reste_a_payer_ttc)}
                      </span>
                    </span>
                    <Icone nom="chevron" className="size-5 shrink-0 text-secondary" />
                  </Link>
                </li>
              )
            })}
          </ul>
        )}
      </main>
    </div>
  )
}
