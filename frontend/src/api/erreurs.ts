/** Lecture des erreurs de l'API (HTTPException → `detail` texte ; 422 → `detail` liste). */
interface DetailValidation {
  loc: Array<string | number>
  msg: string
}

export function messageErreur(erreur: unknown, repli = 'Une erreur est survenue. Réessayez.'): string {
  const detail = (erreur as { detail?: unknown } | undefined)?.detail
  if (typeof detail === 'string') return detail
  if (Array.isArray(detail) && detail.length > 0) return 'Certains champs sont invalides.'
  return repli
}

/** Erreurs 422 par champ du corps de la requête (`loc = ["body", "champ"]`). */
export function erreursParChamp(erreur: unknown): Record<string, string> {
  const detail = (erreur as { detail?: unknown } | undefined)?.detail
  if (!Array.isArray(detail)) return {}
  const resultat: Record<string, string> = {}
  for (const d of detail as DetailValidation[]) {
    const champ = d.loc[0] === 'body' ? d.loc[1] : undefined
    if (typeof champ === 'string' && !resultat[champ]) resultat[champ] = d.msg
  }
  return resultat
}
