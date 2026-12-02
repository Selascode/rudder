/** Contrôles locaux des identifiants (aucun appel externe : SIRENE est hors V1). */

export const sansEspaces = (v: string): string => v.replace(/\s+/g, '')

/** SIRET : 14 chiffres et clé de Luhn (exception documentée : établissements de La Poste). */
export function siretValide(valeur: string): boolean {
  const s = sansEspaces(valeur)
  if (!/^[0-9]{14}$/.test(s)) return false
  if (s.startsWith('356000000')) {
    return [...s].reduce((somme, c) => somme + Number(c), 0) % 5 === 0
  }
  let somme = 0
  for (let i = 0; i < 14; i++) {
    let chiffre = Number(s[13 - i])
    if (i % 2 === 1) {
      chiffre *= 2
      if (chiffre > 9) chiffre -= 9
    }
    somme += chiffre
  }
  return somme % 10 === 0
}

/** IBAN : format et clé modulo 97 (ISO 13616), 34 caractères au plus. */
export function ibanValide(valeur: string): boolean {
  const iban = sansEspaces(valeur).toUpperCase()
  if (!/^[A-Z]{2}[0-9]{2}[A-Z0-9]{11,30}$/.test(iban)) return false
  const reordonne = iban.slice(4) + iban.slice(0, 4)
  let reste = 0
  for (const c of reordonne) {
    const morceau = /[A-Z]/.test(c) ? String(c.charCodeAt(0) - 55) : c
    for (const chiffre of morceau) reste = (reste * 10 + Number(chiffre)) % 97
  }
  return reste === 1
}

/** N° de TVA intracommunautaire : même motif que le backend (^[A-Z]{2}[0-9A-Z]{2,13}$). */
export const tvaIntracomValide = (valeur: string): boolean => /^[A-Z]{2}[0-9A-Z]{2,13}$/.test(sansEspaces(valeur).toUpperCase())

/** Montant ou taux saisi « 5,5 » ou « 5.5 » → « 5.5 » (chaîne, jamais de float : RG_03). */
export function decimalTexte(valeur: string): string | null {
  const v = valeur.trim().replace(',', '.')
  return /^[0-9]+(\.[0-9]{1,2})?$/.test(v) ? v : null
}
