import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { useStatutSession } from './useStatutSession'
import {
  lireDerniereSynchro,
  marquerSynchroEffectuee,
  sauvegarderClientsCache,
  sauvegarderDevisCache,
  sauvegarderPrestationsCache,
} from './cacheLocal'

let dernierRafraichissement = 0
const DELAI_SYNCHRO_MS = 60_000

/**
 * Synchronisation silencieuse en arrière-plan pour la consultation hors ligne
 * (devis, clients et catalogue stockés dans Dexie et purgés à la déconnexion).
 */
export function SynchroHorsLigne() {
  useEffect(() => {
    const maintenant = Date.now()
    if (maintenant - dernierRafraichissement < DELAI_SYNCHRO_MS) return
    dernierRafraichissement = maintenant

    let actif = true
    void Promise.all([
      api.GET('/devis', { params: { query: { decalage: 0 } } }).catch(() => null),
      api.GET('/clients', { params: { query: { decalage: 0 } } }).catch(() => null),
      api.GET('/prestations', { params: { query: { inclure_inactives: false } } }).catch(() => null),
    ]).then(async ([rDevis, rClients, rPrest]) => {
      if (!actif) return
      let auMoinsUn = false
      if (rDevis?.data) {
        await sauvegarderDevisCache(rDevis.data).catch(() => undefined)
        auMoinsUn = true
      }
      if (rClients?.data) {
        await sauvegarderClientsCache(rClients.data).catch(() => undefined)
        auMoinsUn = true
      }
      if (rPrest?.data) {
        await sauvegarderPrestationsCache(rPrest.data).catch(() => undefined)
        auMoinsUn = true
      }
      if (auMoinsUn) await marquerSynchroEffectuee().catch(() => undefined)
    })

    return () => {
      actif = false
    }
  }, [])

  return null
}

/** Bandeau affiché en consultation hors ligne (lecture seule sur données mises en cache). */
export function BandeauLectureHorsLigne() {
  const statut = useStatutSession()
  const [horodatage, setHorodatage] = useState<number | null>(null)

  useEffect(() => {
    if (statut !== 'hors-ligne') return
    void lireDerniereSynchro().then(setHorodatage)
  }, [statut])

  if (statut !== 'hors-ligne') return null

  const libelleDate = horodatage
    ? ` (dernière synchro ${new Date(horodatage).toLocaleTimeString('fr-FR', { hour: '2-digit', minute: '2-digit' })})`
    : ''

  return (
    <p role="status" className="rounded-field border border-warning/40 bg-warning-bg px-4 py-2.5 text-meta font-semibold text-warning-text">
      Mode lecture seule hors ligne{libelleDate} : les modifications nécessitent une connexion.
    </p>
  )
}
