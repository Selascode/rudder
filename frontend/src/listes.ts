/** Les listes de l'API renvoient 200 éléments au plus par page (DEC-023 ; pages : DEC-029). */
export const LIMITE_LISTE = 200

/**
 * « 1 prestation », « 12 prestations » ; « 200 prestations ou plus » quand d'autres éléments
 * restent à charger (par défaut : liste à la limite d'une page de l'API).
 */
export function nombreEnTexte(nombre: number, singulier: string, pluriel: string, incomplet = nombre >= LIMITE_LISTE): string {
  if (incomplet) return `${nombre} ${pluriel} ou plus`
  return `${nombre} ${nombre > 1 ? pluriel : singulier}`
}
