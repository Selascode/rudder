/**
 * Délai de paiement (E05) ↔ `conditions_paiement_defaut` (texte libre côté API).
 * Les textes écrits par l'application sont reconnus au chargement ; tout autre texte
 * est conservé tel quel (choix « autre » sans nombre de jours).
 */
export type ChoixDelai = 'reception' | '30' | '60' | 'autre'

export interface Delai {
  choix: ChoixDelai
  jours: string
}

export function delaiVersTexte({ choix, jours }: Delai): string {
  if (choix === 'reception') return 'Paiement à réception'
  if (choix === '30' || choix === '60') return `Paiement à ${choix} jours`
  return `Paiement à ${jours} jours`
}

export function texteVersDelai(texte: string | null | undefined): Delai {
  if (!texte) return { choix: '30', jours: '' }
  if (/réception/i.test(texte)) return { choix: 'reception', jours: '' }
  const m = /^Paiement à ([0-9]{1,3}) jours$/.exec(texte.trim())
  if (m?.[1] === '30' || m?.[1] === '60') return { choix: m[1], jours: '' }
  return { choix: 'autre', jours: m?.[1] ?? '' }
}
