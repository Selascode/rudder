import { useState } from 'react'
import { Badge } from '../../ui/Badge'
import { ChampRecherche } from '../../ui/ChampRecherche'
import { Chargement, EchecChargement } from '../../ui/Etats'
import { EnTete, Filtres } from '../composants/EnTete'
import { dateHeure } from '../libelles'
import { type FeedbackBetaBo, type FiltreCategorieFeedback, useFeedbacksBeta } from '../requetes'

const FILTRES_CATEGORIES: Array<{ valeur: FiltreCategorieFeedback | null; libelle: string }> = [
  { valeur: null, libelle: 'Tous' },
  { valeur: 'BUG', libelle: 'Bugs' },
  { valeur: 'UX', libelle: 'Ergonomie / UX' },
  { valeur: 'IDEE', libelle: 'Idées' },
  { valeur: 'AUTRE', libelle: 'Autre' },
]

const LIBELLE_CATEGORIE: Record<FiltreCategorieFeedback, string> = {
  BUG: 'Bug',
  UX: 'Ergonomie',
  IDEE: 'Idée',
  AUTRE: 'Autre',
}

const TON_CATEGORIE: Record<FiltreCategorieFeedback, 'erreur' | 'accent' | 'succes' | 'neutre'> = {
  BUG: 'erreur',
  UX: 'accent',
  IDEE: 'succes',
  AUTRE: 'neutre',
}

function correspondRecherche(f: FeedbackBetaBo, recherche: string): boolean {
  const q = recherche.trim().toLowerCase()
  if (!q) return true
  return (
    f.message.toLowerCase().includes(q) ||
    f.page.toLowerCase().includes(q) ||
    (f.entreprise_nom ?? '').toLowerCase().includes(q) ||
    (f.utilisateur_email ?? '').toLowerCase().includes(q)
  )
}

/** Retours bêta envoyés par les testeurs et collègues depuis l'application. */
export function Feedbacks() {
  const [categorie, setCategorie] = useState<FiltreCategorieFeedback | null>(null)
  const [recherche, setRecherche] = useState('')
  const feedbacks = useFeedbacksBeta(categorie)

  const liste = (feedbacks.data ?? []).filter((f) => correspondRecherche(f, recherche))

  return (
    <div className="mx-auto flex max-w-6xl flex-col gap-5">
      <EnTete
        titre="Retours bêta"
        sousTitre={feedbacks.data ? `${liste.length} retour${liste.length > 1 ? 's' : ''} affiché${liste.length > 1 ? 's' : ''}` : undefined}
        recherche={
          <ChampRecherche
            libelle="Rechercher dans les retours"
            placeholder="Message, page, testeur…"
            value={recherche}
            onChange={(e) => setRecherche(e.target.value)}
          />
        }
      />

      <Filtres
        libelle="Catégorie de retour"
        options={FILTRES_CATEGORIES}
        valeur={categorie}
        onChange={setCategorie}
      />

      {feedbacks.isPending && <Chargement libelle="Chargement des retours bêta…" />}
      {feedbacks.isError && <EchecChargement message={feedbacks.error.message} onReessayer={() => void feedbacks.refetch()} />}

      {feedbacks.isSuccess && liste.length === 0 && (
        <div className="rounded-card border border-border bg-surface p-8 text-center">
          <p className="text-section font-bold text-text">Aucun retour pour le moment</p>
          <p className="mt-1 text-corps text-secondary">
            Les testeurs peuvent envoyer un retour à tout moment via le bouton « Avis bêta » dans l’application.
          </p>
        </div>
      )}

      {feedbacks.isSuccess && liste.length > 0 && (
        <div className="flex flex-col gap-3">
          {liste.map((f) => (
            <article key={f.id} className="rounded-card border border-border bg-surface p-5">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex flex-wrap items-center gap-2">
                  <Badge ton={TON_CATEGORIE[f.categorie]}>{LIBELLE_CATEGORIE[f.categorie]}</Badge>
                  <Badge ton="neutre">{f.plateforme.toUpperCase()}</Badge>
                  {f.note !== null && f.note !== undefined && (
                    <span className="rounded-pill bg-bg px-2.5 py-1 text-meta font-bold text-text">
                      Note : {f.note}/5
                    </span>
                  )}
                  <span className="font-mono text-meta text-secondary">{f.page}</span>
                  {f.viewport && <span className="text-meta text-label">({f.viewport})</span>}
                </div>
                <span className="text-meta text-secondary">{dateHeure(f.created_at)}</span>
              </div>

              <p className="mt-3 text-corps whitespace-pre-wrap text-text">{f.message}</p>

              <p className="mt-3 text-meta text-secondary">
                {f.entreprise_nom ?? 'Entreprise sans nom'}
                {f.utilisateur_email ? ` · ${f.utilisateur_email}` : ''}
              </p>
            </article>
          ))}
        </div>
      )}
    </div>
  )
}
