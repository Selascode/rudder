/**
 * Montants en TEXTE de bout en bout (RG_03, DEC-020) : le frontend ne calcule jamais et ne
 * convertit jamais un montant en nombre à virgule flottante. Il met en forme la chaîne
 * renvoyée par l'API et normalise la saisie avant envoi.
 */

/**
 * Espace insécable (U+00A0) : séparateur de milliers et avant « € ». L'espace fine (U+202F)
 * n'est pas dessinée par Plus Jakarta Sans (« 1945,50 € » constaté à l'écran).
 */
const INSECABLE = '\u00a0'

/** « 1900.5 » → « 1 900,50 € » (mise en forme de la chaîne, sans calcul). */
export function formaterEuros(texte: string): string {
  const [entier = '0', decimales = ''] = texte.split('.')
  const groupes = entier.replace(/\B(?=(\d{3})+(?!\d))/g, INSECABLE)
  return `${groupes},${decimales.padEnd(2, '0').slice(0, 2)}${INSECABLE}€`
}

/**
 * Prix unitaire HT saisi (« 45 », « 45,5 », « 1 900,00 ») → texte attendu par l'API
 * (« 45.5 »), ou null s'il est invalide : 8 chiffres avant la virgule et 2 après au plus,
 * jamais négatif (même règle que le type PrixHT du backend).
 */
export function prixTexte(saisie: string): string | null {
  const v = saisie.replace(/[\s\u00a0\u202f]/g, '').replace(',', '.')
  return /^[0-9]{1,8}(\.[0-9]{1,2})?$/.test(v) ? v : null
}

/** Prix de l'API (« 45.50 ») → valeur du champ de saisie (« 45,50 »). */
export const prixSaisie = (texte: string | null): string => (texte ?? '').replace('.', ',')
