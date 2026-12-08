import type { Intervention } from './requetes'

function dateGoogleUtc(iso: string): string {
  return new Date(iso).toISOString().replace(/[-:]/g, '').replace(/\.\d{3}Z$/, 'Z')
}

/**
 * Construit le lien d'ajout direct d'une intervention dans Google Agenda
 * (prérempli avec titre, horaires UTC, adresse du chantier et notes).
 */
export function urlGoogleAgenda(item: Intervention): string {
  const details: string[] = []
  if (item.client_nom) details.push(`Client : ${item.client_nom}`)
  if (item.chantier_libelle) details.push(`Chantier : ${item.chantier_libelle}`)
  if (item.notes) details.push(item.notes)

  const params = new URLSearchParams({
    action: 'TEMPLATE',
    text: item.titre,
    dates: `${dateGoogleUtc(item.date_debut)}/${dateGoogleUtc(item.date_fin)}`,
  })
  if (item.chantier_adresse) params.set('location', item.chantier_adresse)
  if (details.length > 0) params.set('details', details.join('\n'))
  return `https://calendar.google.com/calendar/render?${params.toString()}`
}

/** Page officielle d'import de fichier .ics dans Google Agenda. */
export const URL_IMPORT_GOOGLE_AGENDA = 'https://calendar.google.com/calendar/r/settings/export'

/** Lien Google Maps direct vers l'adresse du chantier. */
export function urlItineraireMaps(adresse: string): string {
  return `https://www.google.com/maps/search/?api=1&query=${encodeURIComponent(adresse)}`
}
