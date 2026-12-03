/**
 * Partage du devis depuis le téléphone de l'artisan (E13). Les API du navigateur ne sont
 * appelées que dans un geste de l'artisan ; aucune ne compte l'envoi : l'écran le trace
 * ensuite, seulement si le partage a abouti.
 */

/** Le navigateur sait-il partager ce fichier (feuille de partage du téléphone) ? */
export function peutPartagerFichier(fichier: File): boolean {
  return typeof navigator.share === 'function' && typeof navigator.canShare === 'function' && navigator.canShare({ files: [fichier] })
}

export type IssuePartage = 'partage' | 'annule'

/** Ouvre la feuille de partage ; « annule » si l'artisan la referme sans choisir. */
export async function partagerFichier(fichier: File, titre: string): Promise<IssuePartage> {
  try {
    await navigator.share({ files: [fichier], title: titre })
    return 'partage'
  } catch (erreur) {
    if (erreur instanceof DOMException && erreur.name === 'AbortError') return 'annule'
    throw erreur
  }
}

/** Téléchargement du fichier (ordinateur, ou navigateur sans partage de fichiers). */
export function telechargerFichier(fichier: File): void {
  const url = URL.createObjectURL(fichier)
  const lien = document.createElement('a')
  lien.href = url
  lien.download = fichier.name
  document.body.append(lien)
  lien.click()
  lien.remove()
  // Laisse au navigateur le temps de démarrer le téléchargement avant de libérer l'URL.
  setTimeout(() => URL.revokeObjectURL(url), 60_000)
}

/** Copie dans le presse-papiers ; false si refusée (Safari après un appel réseau, HTTP…). */
export async function copierTexte(texte: string): Promise<boolean> {
  try {
    await navigator.clipboard.writeText(texte)
    return true
  } catch {
    return false
  }
}
