import { Directory, Filesystem } from '@capacitor/filesystem'
import { Share } from '@capacitor/share'
import { estAppNative } from '../plateforme'

/**
 * Partage du devis depuis le téléphone de l'artisan (E13). Les API du navigateur ne sont
 * appelées que dans un geste de l'artisan ; aucune ne compte l'envoi : l'écran le trace
 * ensuite, seulement si le partage a abouti.
 */

function fichierEnBase64(fichier: File): Promise<string> {
  return new Promise((resolve, reject) => {
    const lecteur = new FileReader()
    lecteur.onerror = () => reject(new Error('Lecture du fichier impossible'))
    lecteur.onload = () => {
      const resultat = typeof lecteur.result === 'string' ? lecteur.result : ''
      const virgule = resultat.indexOf(',')
      resolve(virgule >= 0 ? resultat.slice(virgule + 1) : resultat)
    }
    lecteur.readAsDataURL(fichier)
  })
}

/** Le navigateur (ou l'app native Capacitor) sait-il partager ce fichier ? */
export function peutPartagerFichier(fichier: File): boolean {
  if (estAppNative()) return true
  return typeof navigator.share === 'function' && typeof navigator.canShare === 'function' && navigator.canShare({ files: [fichier] })
}

export type IssuePartage = 'partage' | 'annule'

/** Ouvre la feuille de partage ; « annule » si l'artisan la referme sans choisir. */
export async function partagerFichier(fichier: File, titre: string): Promise<IssuePartage> {
  if (estAppNative()) {
    try {
      const data = await fichierEnBase64(fichier)
      const nomSain = fichier.name.replace(/[^a-zA-Z0-9._-]/g, '_')
      const { uri } = await Filesystem.writeFile({
        path: nomSain,
        data,
        directory: Directory.Cache,
      })
      await Share.share({
        title: titre,
        files: [uri],
        dialogTitle: titre,
      })
      return 'partage'
    } catch (erreur) {
      const msg = erreur instanceof Error ? erreur.message.toLowerCase() : String(erreur).toLowerCase()
      if (msg.includes('cancel') || msg.includes('abort')) return 'annule'
      throw erreur
    }
  }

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
