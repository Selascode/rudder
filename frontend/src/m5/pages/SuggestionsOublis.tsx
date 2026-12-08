import { useState } from 'react'
import { messageErreur } from '../../api/erreurs'
import type { components } from '../../api/schema'
import { formaterEuros } from '../../montants'
import { Alerte } from '../../ui/Alerte'
import { Icone } from '../../ui/Icone'
import { useAjouterLignes, useSuggestionsOublis } from '../requetes'

type Suggestion = components['schemas']['SuggestionOubliOut']

/**
 * Suggestions de postes souvent oubliés sur ce chantier (US-21, E10 et E10 bis 6).
 * RG_01 / RG_02 : jamais ajoutées automatiquement, prix issu du catalogue ou « À renseigner ».
 */
export function SuggestionsOublis({ devisId }: { devisId: string }) {
  const suggestions = useSuggestionsOublis(devisId, true)
  const ajouter = useAjouterLignes(devisId)
  const [ignorees, setIgnorees] = useState<string[]>([])
  const [erreur, setErreur] = useState<string | null>(null)

  const visibles = (suggestions.data ?? []).filter((s) => !ignorees.includes(s.designation))

  const ajouterSuggestion = (s: Suggestion) => {
    setErreur(null)
    const corps = s.prestation_id
      ? { prestation_id: s.prestation_id, quantite: '1' }
      : {
          designation: s.designation,
          type_ligne: s.type_ligne,
          unite: s.unite,
          prix_unitaire_ht: null,
          quantite: '1',
        }
    ajouter.mutate([corps], {
      onSuccess: () => setIgnorees((prev) => [...prev, s.designation]),
      onError: (err) => setErreur(messageErreur(err.erreur, 'Impossible d’ajouter cette ligne.')),
    })
  }

  if (suggestions.isPending) return null
  if (visibles.length === 0) {
    return (
      <p className="rounded-field border border-border bg-bg p-3 text-meta text-secondary">
        Aucun oubli courant détecté sur ce devis.
      </p>
    )
  }

  return (
    <section aria-label="Oublis possibles" className="flex flex-col gap-2 rounded-card border border-border bg-surface p-4">
      <div className="flex items-center gap-2">
        <Icone nom="cible" className="size-4 text-accent" />
        <p className="text-libelle font-bold text-text">Oublis possibles</p>
      </div>
      <ul className="flex flex-col gap-2">
        {visibles.map((s) => (
          <li key={s.designation} className="flex items-start justify-between gap-2 rounded-field border border-border bg-bg p-3">
            <div className="min-w-0 flex-1">
              <p className="text-corps font-bold text-text">{s.designation}</p>
              <p className="text-meta text-secondary">
                {s.raison} · {s.prix_unitaire_ht ? `${formaterEuros(s.prix_unitaire_ht)} HT` : 'Prix à renseigner'}
              </p>
            </div>
            <div className="flex shrink-0 items-center gap-1.5">
              <button
                type="button"
                disabled={ajouter.isPending}
                onClick={() => ajouterSuggestion(s)}
                className="inline-flex h-10 items-center rounded-field bg-primary px-3 text-meta font-bold text-text"
              >
                Ajouter
              </button>
              <button
                type="button"
                aria-label={`Ignorer ${s.designation}`}
                onClick={() => setIgnorees((prev) => [...prev, s.designation])}
                className="inline-flex size-10 items-center justify-center rounded-field border border-border-control bg-surface text-secondary"
              >
                <Icone nom="croix" className="size-4" />
              </button>
            </div>
          </li>
        ))}
      </ul>
      {erreur && <Alerte ton="erreur">{erreur}</Alerte>}
    </section>
  )
}
