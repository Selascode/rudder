/**
 * Révision guidée d'un devis dicté (E10 bis, DEC-051) : une carte par étape.
 * 1 Client · 2 Chantier · 3 à 2 + n une ligne par carte · dernière : Oublis possibles, puis E11.
 */
import { type Devis, estModifiable } from './devis'

export const ETAPE_CLIENT = 1
export const ETAPE_CHANTIER = 2
const PREMIERE_LIGNE = 3

export function nombreEtapes(devis: Devis): number {
  return devis.lignes.length + 3
}

/** Index de la ligne présentée à cette étape, ou null pour une autre étape. */
export function indexLigne(devis: Devis, etape: number): number | null {
  const i = etape - PREMIERE_LIGNE
  return i >= 0 && i < devis.lignes.length ? i : null
}

export function libelleEtape(devis: Devis, etape: number): string {
  if (etape === ETAPE_CLIENT) return 'Client'
  if (etape === ETAPE_CHANTIER) return 'Chantier'
  const i = indexLigne(devis, etape)
  return i === null ? 'Dernière étape' : `Ligne ${i + 1} sur ${devis.lignes.length}`
}

/**
 * Où reprendre : sans client, au client ; sinon à la première ligne que l'IA a signalée et que
 * l'artisan n'a pas encore validée ; sinon à la dernière étape.
 */
export function etapeDeReprise(devis: Devis): number {
  if (!devis.client_id) return ETAPE_CLIENT
  const i = devis.lignes.findIndex((l) => l.faible_confiance_ia)
  return i >= 0 ? PREMIERE_LIGNE + i : nombreEtapes(devis)
}

/** Devis dicté encore modifiable dont la révision n'est pas terminée (bandeau « Reprendre »). */
export function revisionAReprendre(devis: Devis): boolean {
  return Boolean(devis.demande_source_id) && estModifiable(devis) && etapeDeReprise(devis) < nombreEtapes(devis)
}

export function urlRevision(id: string, etape?: number): string {
  return etape === undefined ? `/devis/${id}/revision` : `/devis/${id}/revision/${etape}`
}
