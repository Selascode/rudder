import type { components } from './api/schema'

export type EntreeJournal = components['schemas']['EntreeJournal']
export type StatutAbonnement = 'ACTIF' | 'SUSPENDU' | 'CLOTURE'

/** Libellé et ton du badge d'abonnement (B01). */
export const STATUTS: Record<string, { libelle: string; ton: 'succes' | 'erreur' | 'neutre' }> = {
  ACTIF: { libelle: 'Actif', ton: 'succes' },
  SUSPENDU: { libelle: 'Suspendu', ton: 'erreur' },
  CLOTURE: { libelle: 'Clôturé', ton: 'neutre' },
}

export const ACTEURS: Record<string, string> = { EQUIPE: 'Équipe', UTILISATEUR: 'Utilisateur', SYSTEME: 'Système' }

const nombre = (details: Record<string, unknown> | null | undefined, cle: string): number => {
  const valeur = details?.[cle]
  return typeof valeur === 'number' ? valeur : 0
}
const texte = (details: Record<string, unknown> | null | undefined, cle: string): string | null => {
  const valeur = details?.[cle]
  return typeof valeur === 'string' && valeur.trim() ? valeur : null
}
const pluriel = (n: number, singulier: string, plurielForme = `${singulier}s`) => `${n} ${n > 1 ? plurielForme : singulier}`

/**
 * Titre et sous-titre d'une entrée du journal (B03), lus dans ses `details` (nombres et
 * statuts seulement, DEC-046). Action inconnue : son code brut, jamais une phrase inventée.
 */
export function decrireEntree(entree: Pick<EntreeJournal, 'action' | 'details'>): { titre: string; detail: string | null } {
  const d = entree.details
  switch (entree.action) {
    case 'ONBOARDING_PILOTE':
      return { titre: 'Compte pilote créé', detail: d?.profil_complet === true ? 'Invitation envoyée · profil complet' : 'Invitation envoyée' }
    case 'INVITATION_PILOTE':
      return { titre: 'Invitation renvoyée', detail: 'Lien précédent invalidé' }
    case 'LOGO_PILOTE':
      return { titre: 'Logo déposé', detail: null }
    case 'CATALOGUE_PILOTE': {
      const parties = [pluriel(nombre(d, 'nb_importees'), 'prestation importée', 'prestations importées')]
      if (nombre(d, 'nb_mises_a_jour')) parties.push(pluriel(nombre(d, 'nb_mises_a_jour'), 'mise à jour', 'mises à jour'))
      if (nombre(d, 'nb_erreurs')) parties.push(pluriel(nombre(d, 'nb_erreurs'), 'ligne refusée', 'lignes refusées'))
      return { titre: 'Catalogue pré-rempli', detail: parties.join(' · ') }
    }
    case 'CHANGEMENT_ABONNEMENT': {
      const ancien = texte(d, 'ancien_statut')
      const nouveau = texte(d, 'nouveau_statut')
      const titre = nouveau === 'SUSPENDU' ? 'Abonnement suspendu' : nouveau === 'ACTIF' ? 'Abonnement réactivé' : 'Abonnement modifié'
      return { titre, detail: ancien && nouveau ? `${ancien} → ${nouveau}` : null }
    }
    case 'PURGE_RGPD': {
      const parties = [
        nombre(d, 'audios') && pluriel(nombre(d, 'audios'), 'audio'),
        nombre(d, 'transcriptions') && pluriel(nombre(d, 'transcriptions'), 'transcription'),
        nombre(d, 'saisies_ecrites') && pluriel(nombre(d, 'saisies_ecrites'), 'saisie écrite', 'saisies écrites'),
        nombre(d, 'audios_orphelins') && pluriel(nombre(d, 'audios_orphelins'), 'audio orphelin', 'audios orphelins'),
      ].filter((p): p is string => typeof p === 'string')
      return { titre: 'Purge RGPD des dictées', detail: parties.length ? `${parties.join(' · ')} effacé(s)` : null }
    }
    case 'CLOTURE_ANONYMISATION_RGPD':
      return { titre: 'Clôture et anonymisation', detail: 'RGPD' }
    default:
      return { titre: entree.action, detail: null }
  }
}

/** Détails d'une entrée en une ligne (panneau de B03), motif saisi par l'équipe compris. */
export function detailsEnClair(entree: Pick<EntreeJournal, 'action' | 'details'>): string | null {
  const { detail } = decrireEntree(entree)
  const motif = texte(entree.details, 'motif')
  const parties = [detail, motif && `motif : ${motif}`].filter((p): p is string => Boolean(p))
  return parties.length ? parties.join(' · ') : null
}

/** Contact d'un pilote : prénom et nom, sinon email. */
export const contact = (p: { contact_prenom: string | null; contact_nom: string | null; contact_email: string | null }): string =>
  [p.contact_prenom, p.contact_nom].filter(Boolean).join(' ') || p.contact_email || '—'

/** SIRET lisible : « 812 345 678 00019 ». */
export const siretLisible = (siret: string | null | undefined): string =>
  siret && /^\d{14}$/.test(siret) ? `${siret.slice(0, 3)} ${siret.slice(3, 6)} ${siret.slice(6, 9)} ${siret.slice(9)}` : (siret ?? '—')

const PARIS: Intl.DateTimeFormatOptions = { timeZone: 'Europe/Paris' }
export const moisAnnee = (iso: string): string => new Date(iso).toLocaleDateString('fr-FR', { ...PARIS, month: '2-digit', year: 'numeric' })
export const jourMois = (iso: string): string => new Date(iso).toLocaleDateString('fr-FR', { ...PARIS, day: '2-digit', month: '2-digit' })
export const dateLongue = (iso: string): string => new Date(iso).toLocaleDateString('fr-FR', PARIS)
export const dateHeure = (iso: string): string =>
  `${dateLongue(iso)} à ${new Date(iso).toLocaleTimeString('fr-FR', { ...PARIS, hour: '2-digit', minute: '2-digit' })}`

/** Nombre décimal de l'API (texte JSON) affiché à la française, sans passer par un flottant. */
export const decimalFr = (valeur: string | null | undefined): string => (valeur == null ? '—' : valeur.replace('.', ','))

/** Taux (0,50) en pourcentage entier arrondi, calculé sur le texte en centièmes. */
export function pourcentage(valeur: string | null | undefined): string {
  if (valeur == null) return '—'
  const [entier = '0', decimales = ''] = valeur.split('.')
  const centiemes = Number(entier) * 100 + Number((decimales + '00').slice(0, 2))
  return `${centiemes} %`
}

/** Durée en minutes (texte « 90.50 ») : « 1 h 30 », « 45 min », « 2 j 3 h ». */
export function duree(minutesTexte: string | null | undefined): string {
  if (minutesTexte == null) return '—'
  const minutes = Number(minutesTexte.split('.')[0])
  if (minutes < 60) return `${minutes} min`
  const heures = Math.floor(minutes / 60)
  if (heures < 24) return `${heures} h ${String(minutes % 60).padStart(2, '0')}`
  return `${Math.floor(heures / 24)} j ${heures % 24} h`
}
