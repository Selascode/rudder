import { messageErreur } from '../../api/erreurs'
import { libelleType, uniteCourte } from '../../m3/catalogue'
import { Alerte } from '../../ui/Alerte'
import { Badge } from '../../ui/Badge'
import { Bouton } from '../../ui/Bouton'
import { Carte } from '../../ui/Carte'
import { Icone } from '../../ui/Icone'
import type { Devis } from '../devis'
import { useAjouterOubli, useIgnorerOubli } from '../requetes'

/**
 * US-21 (promu en V1) : suggestions de postes souvent oubliés sur ce chantier (E10 et E10 bis 6).
 * RG_02 : aucun prix n'est jamais inventé ; si la prestation correspond au catalogue de l'artisan,
 * son tarif catalogue est repris à l'ajout, sinon la ligne est « À renseigner ».
 */
export function OublisPossibles({ devis, afficherSiVide = false, dansCarte = false }: {
  devis: Devis
  afficherSiVide?: boolean
  dansCarte?: boolean
}) {
  const ajouter = useAjouterOubli(devis.id)
  const ignorer = useIgnorerOubli(devis.id)
  const oublis = devis.oublis_possibles ?? []
  const enCours = ajouter.isPending || ignorer.isPending
  const erreur = ajouter.error ?? ignorer.error

  if (oublis.length === 0) {
    if (!afficherSiVide) return null
    return (
      <p className="rounded-field border border-border bg-bg p-3.5 text-corps text-secondary">
        Aucun oubli suggéré par l’IA pour ce chantier.
      </p>
    )
  }

  const liste = (
    <div className="flex flex-col gap-2.5">
      <p className="text-meta text-secondary">
        Postes souvent ajoutés sur ce type de chantier. L’ajout reprend votre tarif catalogue s’il existe, sinon « À renseigner ».
      </p>
      <ul aria-label="Suggestions d’oublis possibles" className="flex flex-col gap-2">
        {oublis.map((o) => (
          <li key={o.id} className="flex flex-col gap-2 rounded-field border border-border bg-bg p-3">
            <div className="flex items-start justify-between gap-2">
              <div className="min-w-0 flex-1">
                <p className="text-corps font-bold break-words">{o.designation}</p>
                <p className="text-meta text-secondary">{o.motif}</p>
                <p className="mt-1 flex flex-wrap items-center gap-1.5 text-meta text-label">
                  <span>{libelleType(o.type_ligne)} · {uniteCourte(o.unite)}</span>
                  <Badge ton={o.prestation_id ? 'accent' : 'alerte'}>
                    {o.prestation_id ? 'Catalogue' : 'Prix à renseigner'}
                  </Badge>
                </p>
              </div>
            </div>
            <div className="flex gap-2">
              <Bouton
                variante="secondaire"
                className="h-11! flex-1 px-3! text-libelle!"
                disabled={enCours}
                enCours={ajouter.isPending && ajouter.variables === o.id}
                onClick={() => ajouter.mutate(o.id)}
              >
                <Icone nom="plus" className="size-4 text-accent" />
                Ajouter
              </Bouton>
              <Bouton
                variante="secondaire"
                className="h-11! px-3! text-libelle!"
                disabled={enCours}
                enCours={ignorer.isPending && ignorer.variables === o.id}
                onClick={() => ignorer.mutate(o.id)}
              >
                Ignorer
              </Bouton>
            </div>
          </li>
        ))}
      </ul>
      {erreur && <Alerte ton="erreur">{messageErreur(erreur.erreur)}</Alerte>}
    </div>
  )

  if (dansCarte) return liste
  return (
    <Carte titre="Oublis possibles" action={<Badge ton="accent">{oublis.length}</Badge>}>
      {liste}
    </Carte>
  )
}
