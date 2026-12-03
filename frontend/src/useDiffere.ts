import { useEffect, useState } from 'react'

/** Valeur différée (recherche à la frappe) : une requête après une pause de saisie. */
export function useDiffere<T>(valeur: T, delai = 300): T {
  const [differee, setDifferee] = useState(valeur)
  useEffect(() => {
    const minuteur = setTimeout(() => setDifferee(valeur), delai)
    return () => clearTimeout(minuteur)
  }, [valeur, delai])
  return differee
}
