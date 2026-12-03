/**
 * Retour vers l'écran d'origine après un détour (DEC-033) : ex. depuis le récapitulatif d'un
 * devis vers le profil (E05) ou la fiche client, puis retour au devis une fois enregistré.
 * Le chemin voyage dans l'état de navigation (`navigate(vers, { state: { retour } })`).
 */
export interface EtatRetour {
  retour: string
}

/** Chemin de retour lu dans l'état de navigation ; null s'il est absent ou non interne. */
export function retourDemande(etat: unknown): string | null {
  if (typeof etat !== 'object' || etat === null || !('retour' in etat)) return null
  const { retour } = etat
  // Chemin interne seulement (« /devis/… ») : jamais « //site » ni une URL externe.
  return typeof retour === 'string' && retour.startsWith('/') && !retour.startsWith('//') ? retour : null
}
