/**
 * Jeton d'accès JWT (15 min), conservé **uniquement en mémoire** (DEC-005) : jamais dans
 * localStorage ni IndexedDB, pour qu'un script injecté ne puisse pas le lire. Le refresh
 * token, lui, vit dans un cookie HttpOnly posé par l'API.
 */
type Ecouteur = (jeton: string | null) => void

let jetonCourant: string | null = null
const ecouteurs = new Set<Ecouteur>()

export function lireJeton(): string | null {
  return jetonCourant
}

export function definirJeton(jeton: string | null): void {
  jetonCourant = jeton
  for (const ecouteur of ecouteurs) ecouteur(jeton)
}

export function surChangementJeton(ecouteur: Ecouteur): () => void {
  ecouteurs.add(ecouteur)
  return () => ecouteurs.delete(ecouteur)
}
