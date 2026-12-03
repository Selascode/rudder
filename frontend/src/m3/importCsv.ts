import type { components } from '../api/schema'

export type ResultatImport = components['schemas']['ResultatImport']
export type ErreurImport = components['schemas']['ErreurImport']

/** Dernier import, gardé sur l'appareil pour le lien « Rapport d'erreurs » de E16 (DEC-029). */
export interface RapportImport extends ResultatImport {
  fichier: string
  date: string // ISO 8601
}

/** Formats acceptés par l'API (backend m3_catalogue/import_csv.py), affichés sur l'écran d'import. */
export const FORMAT_IMPORT = {
  types: 'Main-d’œuvre, Fourniture, Forfait',
  unites: 'h, jour, u, forfait, lot, m, ml, m², m³, kg',
} as const

export const NOM_MODELE = 'modele-catalogue-rudder.csv'
const PREFIXE_CLE = 'rudder.import-catalogue.'

/** Une clé par entreprise : un autre compte sur le même appareil ne voit jamais ce rapport. */
const cle = (entrepriseId: string) => `${PREFIXE_CLE}${entrepriseId}`

const estErreur = (v: unknown): v is ErreurImport =>
  typeof v === 'object' && v !== null && 'numero_ligne' in v && typeof v.numero_ligne === 'number' && 'motif_rejet' in v && typeof v.motif_rejet === 'string'

const estRapport = (v: unknown): v is RapportImport =>
  typeof v === 'object' &&
  v !== null &&
  'fichier' in v &&
  typeof v.fichier === 'string' &&
  'date' in v &&
  typeof v.date === 'string' &&
  'nb_importees' in v &&
  typeof v.nb_importees === 'number' &&
  'nb_mises_a_jour' in v &&
  typeof v.nb_mises_a_jour === 'number' &&
  'erreurs' in v &&
  Array.isArray(v.erreurs) &&
  v.erreurs.every(estErreur)

export function enregistrerRapport(entrepriseId: string, rapport: RapportImport): void {
  try {
    localStorage.setItem(cle(entrepriseId), JSON.stringify(rapport))
  } catch {
    // Stockage plein ou interdit (navigation privée) : le rapport reste téléchargeable à l'écran.
  }
}

/** Rapport du dernier import, ou null (aucun import, ou contenu illisible). */
export function lireRapport(entrepriseId: string): RapportImport | null {
  try {
    const brut = localStorage.getItem(cle(entrepriseId))
    const valeur: unknown = brut === null ? null : JSON.parse(brut)
    return estRapport(valeur) ? valeur : null
  } catch {
    return null
  }
}

/** Cellule CSV : guillemets si besoin ; « ' » devant =, +, -, @ pour qu'Excel n'y voie pas une formule. */
function celluleCsv(texte: string): string {
  const sure = /^[=+\-@\t\r]/.test(texte) ? `'${texte}` : texte
  return /[;"\r\n]/.test(sure) ? `"${sure.replaceAll('"', '""')}"` : sure
}

/** Rapport d'erreurs au format CSV (« ; », BOM UTF-8 : Excel l'ouvre avec les accents). */
export function rapportCsv(rapport: RapportImport): string {
  const lignes = [['ligne', 'motif_rejet'], ...rapport.erreurs.map((e) => [String(e.numero_ligne), e.motif_rejet])]
  return '\uFEFF' + lignes.map((l) => l.map(celluleCsv).join(';')).join('\r\n') + '\r\n'
}

/** « tarifs.xlsx » ou « tarifs.csv » → « tarifs-erreurs.csv » (le rapport est toujours un CSV). */
export const nomRapport = (fichier: string) => `${fichier.replace(/\.(csv|xlsx)$/i, '')}-erreurs.csv`

/** Téléchargement d'un fichier produit dans le navigateur (lien temporaire). */
export function telecharger(nom: string, contenu: Blob): void {
  const url = URL.createObjectURL(contenu)
  const lien = document.createElement('a')
  lien.href = url
  lien.download = nom
  document.body.append(lien)
  lien.click()
  lien.remove()
  URL.revokeObjectURL(url)
}

export const telechargerRapport = (rapport: RapportImport) =>
  telecharger(nomRapport(rapport.fichier), new Blob([rapportCsv(rapport)], { type: 'text/csv;charset=utf-8' }))
