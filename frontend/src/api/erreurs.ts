import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'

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

/** Échec d'une mutation : statut HTTP et corps (`detail`) pour l'affichage par champ. */
export interface EchecApi {
  statut: number
  erreur: unknown
}

/**
 * Répartit une erreur d'API sur un formulaire : 422 par champ, 409 sur le champ `conflit`
 * (ex. désignation déjà utilisée). Renvoie le message à afficher globalement, ou null si
 * tout a été placé sous un champ.
 */
export function placerErreurs<T extends FieldValues>(echec: EchecApi, champs: Array<Path<T>>, setError: UseFormSetError<T>, conflit?: Path<T>): string | null {
  if (echec.statut === 409 && conflit) {
    setError(conflit, { message: messageErreur(echec.erreur) })
    return null
  }
  let place = false
  for (const [champ, message] of Object.entries(erreursParChamp(echec.erreur))) {
    const cible = champs.find((c) => c === champ)
    if (cible) {
      setError(cible, { message })
      place = true
    }
  }
  return place ? null : messageErreur(echec.erreur)
}
