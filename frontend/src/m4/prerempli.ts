/**
 * Préremplissage des formulaires client et chantier à partir d'une dictée (DEC-049) : le nom,
 * le type et l'adresse cités voyagent dans l'état de navigation, à côté de `retour`
 * (`navigate(vers, { state: { retour, prerempli } })`). Rien n'est créé sans l'artisan.
 */
export interface Prerempli {
  nom: string | null
  type_client: 'PARTICULIER' | 'PRO' | null
  chantier_libelle: string | null
  chantier_adresse: string | null
}

export const AUCUN_PREREMPLI: Prerempli = { nom: null, type_client: null, chantier_libelle: null, chantier_adresse: null }

function texte(source: object, cle: string): string | null {
  const valeur: unknown = Reflect.get(source, cle)
  return typeof valeur === 'string' && valeur.trim() ? valeur.trim() : null
}

/** Préremplissage lu dans l'état de navigation ; champs absents ou invalides : null. */
export function prerempliDemande(etat: unknown): Prerempli {
  if (typeof etat !== 'object' || etat === null || !('prerempli' in etat)) return AUCUN_PREREMPLI
  const source: unknown = etat.prerempli
  if (typeof source !== 'object' || source === null) return AUCUN_PREREMPLI
  const type = texte(source, 'type_client')
  return {
    nom: texte(source, 'nom'),
    type_client: type === 'PARTICULIER' || type === 'PRO' ? type : null,
    chantier_libelle: texte(source, 'chantier_libelle'),
    chantier_adresse: texte(source, 'chantier_adresse'),
  }
}

// Civilités ignorées pour chercher un client cité (« M. Garnier » -> « Garnier »).
const CIVILITES = new Set(['m', 'mr', 'monsieur', 'mme', 'madame', 'mlle', 'mademoiselle', 'mm', 'messieurs', 'mesdames'])

/** Mot le plus long d'un nom cité, sans civilité : point de départ de la recherche. */
export function motDeRecherche(nom: string): string {
  const mots = nom.split(/[\s.,'’-]+/).filter((m) => m && !CIVILITES.has(m.toLocaleLowerCase('fr')))
  return mots.reduce((long, m) => (m.length > long.length ? m : long), '')
}
