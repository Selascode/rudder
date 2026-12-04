/**
 * Délai de paiement (E05) ↔ `conditions_paiement_defaut` (texte libre côté API).
 * Seuls les textes écrits par l'application sont reconnus au chargement, à l'identique ; tout
 * autre texte (ex. « Paiement à 30 jours à réception de facture ») reste dans « Autre », tel
 * quel : enregistrer E05 ne le réécrit jamais.
 */
export type ChoixDelai = 'reception' | '30' | '60' | 'autre'

export interface Delai {
  choix: ChoixDelai
  /** « Autre » : un nombre de jours (« 45 ») ou les conditions en texte libre. */
  autre: string
}

const RECEPTION = 'Paiement à réception'
const EN_JOURS = /^Paiement à ([0-9]{1,3}) jours$/
const NOMBRE_DE_JOURS = /^[0-9]{1,3}$/

export function delaiVersTexte({ choix, autre }: Delai): string {
  if (choix === 'reception') return RECEPTION
  if (choix === '30' || choix === '60') return `Paiement à ${choix} jours`
  const texte = autre.trim()
  return NOMBRE_DE_JOURS.test(texte) ? `Paiement à ${texte} jours` : texte
}

export function texteVersDelai(texte: string | null | undefined): Delai {
  const t = texte ?? '' // déjà sans espaces autour (API)
  if (t === '') return { choix: '30', autre: '' }
  if (t === RECEPTION) return { choix: 'reception', autre: '' }
  const jours = EN_JOURS.exec(t)?.[1]
  if (jours === '30' || jours === '60') return { choix: jours, autre: '' }
  return { choix: 'autre', autre: jours ?? t }
}
