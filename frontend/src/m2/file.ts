import Dexie, { type EntityTable, liveQuery } from 'dexie'
import { useEffect, useState } from 'react'
import { api } from '../api/client'
import { messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import { lireJeton } from '../auth/jeton'
import { identiteDuJeton, lireSessionConnue } from '../auth/sessionConnue'

export type Demande = components['schemas']['DemandeOut']

/**
 * File locale des dictées (US-10, DEC-040) : toute capture est d'abord écrite sur le
 * téléphone avec sa clé d'idempotence, puis envoyée. Elle n'est effacée qu'une fois reçue par
 * le serveur (200 ou 202) : un envoi coupé se rejoue sans doublon, le serveur reconnaissant
 * la clé. Effacée aussi à la déconnexion (rien ne reste sur un appareil partagé).
 *
 * Chaque capture porte son auteur : faite hors ligne (DEC-042), elle ne part que sous ce
 * compte ; si un autre compte se connecte sur le téléphone, elle est effacée.
 */
export interface Capture {
  /** `idempotency_key` envoyée au serveur. */
  cle: string
  /** Auteur (absent pour une capture antérieure à DEC-042 : attribuée au compte connecté). */
  utilisateur_id?: string
  type_source: 'VOCAL' | 'ECRIT'
  texte?: string
  audio?: Blob
  duree_secondes?: number
  cree_le: number
  /** `attente` : à envoyer ; `refusee` : refusée par le serveur, gardée jusqu'au choix de l'artisan. */
  etat: 'attente' | 'refusee'
  /** Refus du serveur : message et statut HTTP (403 : consentement à redonner). */
  message?: string
  statut_refus?: number
}

class BaseDictees extends Dexie {
  declare captures: EntityTable<Capture, 'cle'>

  constructor() {
    super('rudder-dictees')
    this.version(1).stores({ captures: 'cle, cree_le' })
  }
}

const base = new BaseDictees()

/** Nouvelle capture en attente d'envoi ; rend sa clé d'idempotence. */
export async function ajouterCapture(capture: Pick<Capture, 'type_source' | 'texte' | 'audio' | 'duree_secondes'>): Promise<string> {
  const cle = crypto.randomUUID()
  const utilisateur_id = identiteDuJeton(lireJeton())?.utilisateur_id ?? lireSessionConnue()?.utilisateur_id
  await base.captures.add({ ...capture, cle, utilisateur_id, cree_le: Date.now(), etat: 'attente' })
  return cle
}

export const supprimerCapture = (cle: string) => base.captures.delete(cle)

/** Refusée puis corrigée (ex. consentement redonné) : la capture repart dans la file. */
export const remettreEnAttente = (cle: string) => base.captures.update(cle, { etat: 'attente', message: undefined, statut_refus: undefined })

/** Déconnexion : plus rien sur le téléphone. */
export const viderCaptures = () => base.captures.clear()

export const compterCaptures = () => base.captures.count()

/** Captures du téléphone, de la plus ancienne à la plus récente, tenues à jour en direct. */
export function useCaptures(): Capture[] | undefined {
  const [captures, setCaptures] = useState<Capture[]>()
  useEffect(() => {
    const abonnement = liveQuery(() => base.captures.orderBy('cree_le').toArray()).subscribe({
      next: setCaptures,
      error: () => setCaptures([]),
    })
    return () => abonnement.unsubscribe()
  }, [])
  return captures
}

// ---------------------------------------------------------------------------
// Envoi
// ---------------------------------------------------------------------------

/** Refus définitifs : renvoyer la même capture donnerait la même réponse. */
const REFUS = new Set([403, 413, 415, 422])

type ResultatEnvoi = { type: 'recue'; demande: Demande } | { type: 'refusee'; message: string; statut: number } | { type: 'reportee' }

function formulaire(capture: Capture): FormData {
  const donnees = new FormData()
  donnees.append('idempotency_key', capture.cle)
  donnees.append('type_source', capture.type_source)
  if (capture.texte !== undefined) donnees.append('texte', capture.texte)
  if (capture.duree_secondes !== undefined) donnees.append('duree_secondes', String(capture.duree_secondes))
  if (capture.audio) donnees.append('fichier', capture.audio, 'dictee')
  return donnees
}

async function envoyer(capture: Capture): Promise<ResultatEnvoi> {
  let reponse
  try {
    reponse = await api.POST('/demandes', {
      // Le schéma OpenAPI type le fichier en `string` : le corps réel est le FormData.
      body: { idempotency_key: capture.cle, type_source: capture.type_source },
      bodySerializer: () => formulaire(capture),
    })
  } catch {
    return { type: 'reportee' } // réseau absent ou coupé : la capture reste dans la file
  }
  const { data, error, response } = reponse
  if (data) return { type: 'recue', demande: data }
  if (REFUS.has(response.status)) return { type: 'refusee', message: messageErreur(error, 'Dictée refusée par le serveur.'), statut: response.status }
  return { type: 'reportee' } // session expirée (401), serveur indisponible (5xx) : plus tard
}

/** Clé d'idempotence -> demande créée (ou retrouvée) par le serveur. */
export type Envois = Map<string, Demande>

/** Captures envoyées depuis l'ouverture de l'app : l'écran de capture y retrouve sa demande. */
const envoyees: Envois = new Map()
export const demandeEnvoyee = (cle: string): Demande | undefined => envoyees.get(cle)

async function passe(): Promise<Envois> {
  const recues: Envois = new Map()
  // Hors ligne (DEC-042) : pas de jeton, rien ne part ; tout attend la reconnexion.
  const moi = identiteDuJeton(lireJeton())?.utilisateur_id
  if (!moi) return recues
  // Dictées d'un autre compte : jamais envoyées sous celui-ci, effacées (avertissement à la connexion).
  await base.captures.filter((c) => c.utilisateur_id !== undefined && c.utilisateur_id !== moi).delete()
  const enAttente = await base.captures.orderBy('cree_le').filter((c) => c.etat === 'attente').toArray()
  for (const capture of enAttente) {
    const resultat = await envoyer(capture)
    if (resultat.type === 'recue') {
      envoyees.set(capture.cle, resultat.demande) // avant l'effacement, que les écrans observent
      recues.set(capture.cle, resultat.demande)
      await base.captures.delete(capture.cle)
    } else if (resultat.type === 'refusee') {
      await base.captures.update(capture.cle, { etat: 'refusee', message: resultat.message, statut_refus: resultat.statut })
    } else {
      break // hors-ligne : inutile d'essayer les suivantes
    }
  }
  return recues
}

let derniere: Promise<Envois> = Promise.resolve<Envois>(new Map())

/**
 * Envoie les captures en attente, une à une, dans l'ordre. Les appels sont mis à la suite :
 * jamais deux envois simultanés de la même capture, et une capture ajoutée pendant une passe
 * est prise par la suivante.
 */
export function synchroniser(): Promise<Envois> {
  derniere = derniere.catch(() => new Map()).then(passe)
  return derniere
}
