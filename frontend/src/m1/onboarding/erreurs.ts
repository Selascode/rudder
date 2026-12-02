import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'
import { erreursParChamp, messageErreur } from '../../api/erreurs'
import type { EchecApi } from '../requetes'

/**
 * Répartit une erreur de PATCH /entreprise : 409 (SIRET déjà utilisé) et 422 par champ sur
 * le formulaire ; le reste (dont la règle de franchise en base) en message global.
 */
export function appliquerErreurs<T extends FieldValues>(echec: EchecApi, champs: Array<Path<T>>, setError: UseFormSetError<T>): string | null {
  if (echec.statut === 409 && champs.includes('siret' as Path<T>)) {
    setError('siret' as Path<T>, { message: messageErreur(echec.erreur) })
    return null
  }
  const parChamp = erreursParChamp(echec.erreur)
  let place = false
  for (const [champ, message] of Object.entries(parChamp)) {
    if (champs.includes(champ as Path<T>)) {
      setError(champ as Path<T>, { message })
      place = true
    }
  }
  return place ? null : messageErreur(echec.erreur)
}
