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

/** Code APE recopié de l'Insee (« 43.22a ») → « 4322A » ; même normalisation que l'API (DEC-018). */
export const normaliserCodeApe = (valeur: string): string => valeur.replace(/[.\s]/g, '').toUpperCase()

/** Code NAF rév. 2 : 4 chiffres et une lettre (CHECK ck_entreprise_code_ape). */
export const codeApeValide = (valeur: string): boolean => /^[0-9]{4}[A-Z]$/.test(normaliserCodeApe(valeur))

/** Date du jour à Paris au format AAAA-MM-JJ (référence des échéances légales, comme l'API). */
export const aujourdHuiParis = (maintenant: Date = new Date()): string =>
  new Intl.DateTimeFormat('en-CA', { timeZone: 'Europe/Paris', year: 'numeric', month: '2-digit', day: '2-digit' }).format(maintenant)

/**
 * Attestation décennale expirée : date antérieure au jour (le jour même reste valable).
 * Même règle que `decennale_expiree` de l'API (DEC-018), appliquée pendant la saisie ;
 * à l'affichage d'une entreprise enregistrée, c'est l'indicateur de l'API qui fait foi.
 */
export const decennaleExpiree = (dateIso: string, aujourdHui: string = aujourdHuiParis()): boolean =>
  /^[0-9]{4}-[0-9]{2}-[0-9]{2}$/.test(dateIso) && dateIso < aujourdHui

/** « 2027-12-31 » → « 31/12/2027 » (sans passer par Date : aucun décalage de fuseau). */
export const dateFr = (dateIso: string): string => dateIso.split('-').reverse().join('/')
