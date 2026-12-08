/**
 * Registre UNIQUE des fonctionnalités maquettées mais pas encore disponibles (DEC-026,
 * CLAUDE.md §6). Toutes les fonctionnalités maquettées sont désormais implémentées (DEC-059).
 */
export interface EntreeBientot {
  /** Nom de la fonctionnalité, lu par les lecteurs d'écran avec « Bientôt disponible ». */
  libelle: string
  /** Écran de la maquette Figma (docs/MAQUETTES.md) : E mobile, D PC, B back-office. */
  ecran: string
  /** US ou version qui l'activera. */
  activation: string
}

export const BIENTOT: Record<string, EntreeBientot> = {}

export type IdBientot = keyof typeof BIENTOT
