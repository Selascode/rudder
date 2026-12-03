import type { Devis } from '../m5/devis'

/** Envoyable : validé ou déjà envoyé (renvoi), jamais archivé (même règle que l'API, 409). */
export const estEnvoyable = (devis: Pick<Devis, 'statut' | 'archive_le'>): boolean =>
  devis.archive_le === null && (devis.statut === 'VALIDE' || devis.statut === 'ENVOYE')
