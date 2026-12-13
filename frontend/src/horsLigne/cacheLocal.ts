import Dexie, { type EntityTable } from 'dexie'
import { lireJeton } from '../auth/jeton'
import { identiteDuJeton, lireSessionConnue } from '../auth/sessionConnue'
import type { Prestation } from '../m3/catalogue'
import type { Client, FicheClient } from '../m4/clients'
import type { Devis, ResumeDevis } from '../m5/devis'

export interface EntreeDevisCache {
  id: string
  utilisateur_id: string
  resume: ResumeDevis
  detail?: Devis
  mis_a_jour_le: number
}

export interface EntreeClientCache {
  id: string
  utilisateur_id: string
  resume: Client
  detail?: FicheClient
  mis_a_jour_le: number
}

export interface EntreePrestationCache {
  id: string
  utilisateur_id: string
  prestation: Prestation
  mis_a_jour_le: number
}

export interface MetaSynchroCache {
  cle: 'synchro'
  utilisateur_id: string
  derniere_synchro: number
}

class BaseCacheHorsLigne extends Dexie {
  declare devis: EntityTable<EntreeDevisCache, 'id'>
  declare clients: EntityTable<EntreeClientCache, 'id'>
  declare prestations: EntityTable<EntreePrestationCache, 'id'>
  declare meta: EntityTable<MetaSynchroCache, 'cle'>

  constructor() {
    super('rudder-cache-hors-ligne')
    this.version(1).stores({
      devis: 'id, utilisateur_id',
      clients: 'id, utilisateur_id',
      prestations: 'id, utilisateur_id',
      meta: 'cle',
    })
  }
}

const baseCache = new BaseCacheHorsLigne()

function utilisateurCourant(): string {
  return identiteDuJeton(lireJeton())?.utilisateur_id ?? lireSessionConnue()?.utilisateur_id ?? 'anonyme'
}

export async function viderCacheHorsLigne(): Promise<void> {
  await Promise.all([
    baseCache.devis.clear(),
    baseCache.clients.clear(),
    baseCache.prestations.clear(),
    baseCache.meta.clear(),
  ])
}

async function assurerMembreIdentique(uid: string): Promise<void> {
  const meta = await baseCache.meta.get('synchro')
  if (meta && meta.utilisateur_id !== uid) {
    await viderCacheHorsLigne()
  }
}

export async function marquerSynchroEffectuee(): Promise<void> {
  const uid = utilisateurCourant()
  await assurerMembreIdentique(uid)
  await baseCache.meta.put({ cle: 'synchro', utilisateur_id: uid, derniere_synchro: Date.now() })
}

export async function lireDerniereSynchro(): Promise<number | null> {
  const uid = utilisateurCourant()
  const meta = await baseCache.meta.get('synchro')
  if (!meta || meta.utilisateur_id !== uid) return null
  return meta.derniere_synchro
}

export async function sauvegarderDevisCache(liste: ResumeDevis[]): Promise<void> {
  const uid = utilisateurCourant()
  await assurerMembreIdentique(uid)
  const existants = await baseCache.devis.where('utilisateur_id').equals(uid).toArray()
  const details = new Map(existants.map((e) => [e.id, e.detail]))
  const maintenant = Date.now()
  await baseCache.devis.bulkPut(
    liste.map((resume) => ({
      id: resume.id,
      utilisateur_id: uid,
      resume,
      detail: details.get(resume.id),
      mis_a_jour_le: maintenant,
    })),
  )
}

export async function sauvegarderDetailDevisCache(detail: Devis): Promise<void> {
  const uid = utilisateurCourant()
  await assurerMembreIdentique(uid)
  const resume: ResumeDevis = {
    id: detail.id,
    dossier_id: detail.dossier_id,
    numero: detail.numero,
    numero_dossier: detail.numero_dossier,
    numero_version: detail.numero_version,
    type_devis: detail.type_devis,
    devis_principal_id: detail.devis_principal_id,
    statut: detail.statut,
    mode_creation: detail.mode_creation,
    objet: detail.objet,
    client_id: detail.client_id,
    client_nom: detail.client_nom,
    total_ht: detail.total_ht,
    total_ttc: detail.total_ttc,
    created_at: detail.created_at,
    valide_le: detail.valide_le,
    envoye_le: detail.envoye_le,
    reponse_client_le: detail.reponse_client_le,
    archive_le: detail.archive_le,
  }
  await baseCache.devis.put({ id: detail.id, utilisateur_id: uid, resume, detail, mis_a_jour_le: Date.now() })
}

export async function lireDevisCache(): Promise<ResumeDevis[]> {
  const uid = utilisateurCourant()
  const lignes = await baseCache.devis.where('utilisateur_id').equals(uid).toArray()
  return lignes
    .map((l) => l.resume)
    .sort((a, b) => new Date(b.created_at).getTime() - new Date(a.created_at).getTime())
}

export async function lireDetailDevisCache(id: string): Promise<Devis | null> {
  const uid = utilisateurCourant()
  const entree = await baseCache.devis.get(id)
  if (!entree || entree.utilisateur_id !== uid || !entree.detail) return null
  return entree.detail
}

export async function sauvegarderClientsCache(liste: Client[]): Promise<void> {
  const uid = utilisateurCourant()
  await assurerMembreIdentique(uid)
  const existants = await baseCache.clients.where('utilisateur_id').equals(uid).toArray()
  const details = new Map(existants.map((e) => [e.id, e.detail]))
  const maintenant = Date.now()
  await baseCache.clients.bulkPut(
    liste.map((resume) => ({
      id: resume.id,
      utilisateur_id: uid,
      resume,
      detail: details.get(resume.id),
      mis_a_jour_le: maintenant,
    })),
  )
}

export async function sauvegarderDetailClientCache(detail: FicheClient): Promise<void> {
  const uid = utilisateurCourant()
  await assurerMembreIdentique(uid)
  const resume: Client = {
    id: detail.id,
    nom_ou_raison_sociale: detail.nom_ou_raison_sociale,
    type_client: detail.type_client,
    siret: detail.siret,
    email: detail.email,
    telephone: detail.telephone,
    adresse_facturation: detail.adresse_facturation,
    actif: detail.actif,
    nb_devis_en_cours: detail.nb_devis_en_cours,
    created_at: detail.created_at,
  }
  await baseCache.clients.put({ id: detail.id, utilisateur_id: uid, resume, detail, mis_a_jour_le: Date.now() })
}

export async function lireClientsCache(): Promise<Client[]> {
  const uid = utilisateurCourant()
  const lignes = await baseCache.clients.where('utilisateur_id').equals(uid).toArray()
  return lignes.map((l) => l.resume).sort((a, b) => a.nom_ou_raison_sociale.localeCompare(b.nom_ou_raison_sociale, 'fr'))
}

export async function lireDetailClientCache(id: string): Promise<FicheClient | null> {
  const uid = utilisateurCourant()
  const entree = await baseCache.clients.get(id)
  if (!entree || entree.utilisateur_id !== uid || !entree.detail) return null
  return entree.detail
}

export async function sauvegarderPrestationsCache(liste: Prestation[]): Promise<void> {
  const uid = utilisateurCourant()
  await assurerMembreIdentique(uid)
  const maintenant = Date.now()
  await baseCache.prestations.bulkPut(
    liste.map((prestation) => ({
      id: prestation.id,
      utilisateur_id: uid,
      prestation,
      mis_a_jour_le: maintenant,
    })),
  )
}

export async function lirePrestationsCache(): Promise<Prestation[]> {
  const uid = utilisateurCourant()
  const lignes = await baseCache.prestations.where('utilisateur_id').equals(uid).toArray()
  return lignes.map((l) => l.prestation).sort((a, b) => a.designation.localeCompare(b.designation, 'fr'))
}
