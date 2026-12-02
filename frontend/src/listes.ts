/** Les listes de l'API renvoient 200 éléments au plus, sans pagination (DEC-023). */
export const LIMITE_LISTE = 200

/** « 1 prestation », « 12 prestations » ; « 200 prestations ou plus » à la limite de l'API. */
export function nombreEnTexte(nombre: number, singulier: string, pluriel: string): string {
  if (nombre >= LIMITE_LISTE) return `${LIMITE_LISTE} ${pluriel} ou plus`
  return `${nombre} ${nombre > 1 ? pluriel : singulier}`
}
