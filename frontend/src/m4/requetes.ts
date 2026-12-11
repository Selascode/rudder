import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import {
  lireClientsCache,
  lireDetailClientCache,
  sauvegarderClientsCache,
  sauvegarderDetailClientCache,
} from '../horsLigne/cacheLocal'
import { useStatutSession } from '../horsLigne/useStatutSession'
import { LIMITE_LISTE } from '../listes'
import type { Chantier, Client, FicheClient, PieceDossier, TypeClient } from './clients'

type CreationClient = components['schemas']['ClientCreate']
type MiseAJourClient = components['schemas']['ClientUpdate']
type CreationChantier = components['schemas']['ChantierCreate']
type MiseAJourChantier = components['schemas']['ChantierUpdate']
type CreationNote = components['schemas']['NoteCreate']

const CLE = ['clients'] as const
const cleFiche = (id: string) => [...CLE, 'fiche', id] as const
const echec = (statut: number, erreur: unknown): EchecApi => ({ statut, erreur })

function filtrerClientsLocaux(
  liste: Client[],
  { q, type, avecDevisEnCours }: { q: string; type?: TypeClient; avecDevisEnCours?: boolean },
) {
  const terme = q.trim().toLowerCase()
  return liste.filter((c) => {
    if (type && c.type_client !== type) return false
    if (avecDevisEnCours && c.nb_devis_en_cours <= 0) return false
    if (!terme) return true
    return (
      c.nom_ou_raison_sociale.toLowerCase().includes(terme) ||
      (c.email ?? '').toLowerCase().includes(terme) ||
      (c.telephone ?? '').toLowerCase().includes(terme) ||
      (c.adresse_facturation ?? '').toLowerCase().includes(terme)
    )
  })
}

/** GET /clients : recherche sur le nom, filtre par type, actifs seulement (première page). */
export function useClients({ q = '', type, avecDevisEnCours = false }: { q?: string; type?: TypeClient; avecDevisEnCours?: boolean } = {}) {
  const statutSession = useStatutSession()
  const horsLigne = statutSession === 'hors-ligne'
  return useQuery({
    queryKey: [...CLE, 'liste', { q, type, avecDevisEnCours, horsLigne }],
    placeholderData: keepPreviousData, // pas d'écran vide entre deux frappes
    queryFn: async () => {
      if (horsLigne) {
        const cache = await lireClientsCache()
        return filtrerClientsLocaux(cache, { q, type, avecDevisEnCours })
      }
      const { data, error } = await api.GET('/clients', {
        params: { query: { q: q || undefined, type_client: type, avec_devis_en_cours: avecDevisEnCours || undefined } },
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger vos clients.'))
      if (q === '' && !type && !avecDevisEnCours) void sauvegarderClientsCache(data)
      return data
    },
  })
}

/** GET /clients page par page (E18, sélecteur) : 200 par page, `decalage` pour la suivante. */
export function usePagesClients({ q = '', type, avecDevisEnCours = false }: { q?: string; type?: TypeClient; avecDevisEnCours?: boolean } = {}) {
  const statutSession = useStatutSession()
  const horsLigne = statutSession === 'hors-ligne'
  return useInfiniteQuery({
    queryKey: [...CLE, 'liste', 'pages', { q, type, avecDevisEnCours, horsLigne }],
    placeholderData: keepPreviousData,
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => {
      if (horsLigne) {
        if (pageParam > 0) return []
        const cache = await lireClientsCache()
        return filtrerClientsLocaux(cache, { q, type, avecDevisEnCours })
      }
      const { data, error } = await api.GET('/clients', {
        params: {
          query: {
            q: q || undefined,
            type_client: type,
            avec_devis_en_cours: avecDevisEnCours || undefined,
            decalage: pageParam,
          },
        },
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger vos clients.'))
      if (pageParam === 0 && q === '' && !type && !avecDevisEnCours) void sauvegarderClientsCache(data)
      return data
    },
    getNextPageParam: (page, pages) => (page.length === LIMITE_LISTE ? pages.length * LIMITE_LISTE : undefined),
  })
}

/** GET /clients/compteur (accueil E07) : nombre de clients actifs, sans plafond. */
export function useNombreClients(actif: boolean) {
  return useQuery({
    enabled: actif,
    queryKey: [...CLE, 'compteur'],
    refetchOnMount: 'always', // relu à chaque retour sur l'accueil : jamais un chiffre périmé
    queryFn: async () => {
      const { data, error } = await api.GET('/clients/compteur')
      if (!data) throw new Error(messageErreur(error, 'Impossible de compter vos clients.'))
      return data.clients
    },
  })
}

/** GET /clients/{id} : coordonnées, chantiers actifs, devis (US-34) et pièces (US-35). */
export function useClient(id: string) {
  const statutSession = useStatutSession()
  const horsLigne = statutSession === 'hors-ligne'
  return useQuery({
    queryKey: horsLigne ? [...cleFiche(id), 'hors-ligne'] : cleFiche(id),
    queryFn: async () => {
      if (horsLigne) {
        const cache = await lireDetailClientCache(id)
        if (!cache) throw new Error('Client non disponible hors ligne.')
        return cache
      }
      const { data, error } = await api.GET('/clients/{client_id}', { params: { path: { client_id: id } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger la fiche client.'))
      void sauvegarderDetailClientCache(data)
      return data
    },
  })
}

export type DossierClientComplet = components['schemas']['DossierClientCompletOut']

/** GET /clients/{id}/dossier-complet (US-36) : indicateurs financiers, factures, interventions, chronologie. */
export function useDossierClientComplet(id: string) {
  const statutSession = useStatutSession()
  return useQuery<DossierClientComplet>({
    enabled: Boolean(id) && statutSession !== 'hors-ligne',
    queryKey: [...cleFiche(id), 'dossier-complet'],
    queryFn: async () => {
      const { data, error } = await api.GET('/clients/{client_id}/dossier-complet', {
        params: { path: { client_id: id } },
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger le dossier complet du client.'))
      return data
    },
  })
}

function useApresEcritureClient() {
  const queryClient = useQueryClient()
  return (fiche: FicheClient) => {
    queryClient.setQueryData(cleFiche(fiche.id), fiche)
    void queryClient.invalidateQueries({ queryKey: [...CLE, 'liste'] })
  }
}

/** POST /clients : client et premier chantier facultatif, créés ensemble (tout ou rien). */
export function useCreerClient() {
  const apres = useApresEcritureClient()
  return useMutation<FicheClient, EchecApi, CreationClient>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/clients', { body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useModifierClient(id: string) {
  const apres = useApresEcritureClient()
  return useMutation<FicheClient, EchecApi, MiseAJourClient>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.PATCH('/clients/{client_id}', { params: { path: { client_id: id } }, body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

/** Ajout ou modification d'un chantier : la fiche du client est relue ensuite. */
export function useAjouterChantier(clientId: string) {
  const queryClient = useQueryClient()
  return useMutation<Chantier, EchecApi, CreationChantier>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/clients/{client_id}/chantiers', { params: { path: { client_id: clientId } }, body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: cleFiche(clientId) }),
  })
}

export function useModifierChantier(clientId: string, chantierId: string) {
  const queryClient = useQueryClient()
  return useMutation<Chantier, EchecApi, MiseAJourChantier>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.PATCH('/chantiers/{chantier_id}', { params: { path: { chantier_id: chantierId } }, body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: cleFiche(clientId) }),
  })
}

/** POST /clients/{id}/notes : ajoute une note au client ou à un chantier (US-35). */
export function useAjouterNote(clientId: string) {
  const queryClient = useQueryClient()
  return useMutation<PieceDossier, EchecApi, CreationNote>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/clients/{client_id}/notes', {
        params: { path: { client_id: clientId } },
        body: corps,
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: cleFiche(clientId) }),
  })
}

/** POST /clients/{id}/photos : dépose une photo PNG/JPG (≤ 5 Mo) sur S3 privé (US-35). */
export function useAjouterPhoto(clientId: string) {
  const queryClient = useQueryClient()
  return useMutation<PieceDossier, EchecApi, { fichier: File; chantierId?: string; clientIdCible?: string }>({
    mutationFn: async ({ fichier, chantierId, clientIdCible }) => {
      const cible = clientIdCible ?? clientId
      const { data, error, response } = await api.POST('/clients/{client_id}/photos', {
        params: { path: { client_id: cible }, query: chantierId ? { chantier_id: chantierId } : undefined },
        body: { fichier: fichier.name },
        bodySerializer: () => {
          const formulaire = new FormData()
          formulaire.append('fichier', fichier)
          return formulaire
        },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: (_data, vars) => queryClient.invalidateQueries({ queryKey: cleFiche(vars.clientIdCible ?? clientId) }),
  })
}

/** DELETE /pieces/{piece_id} : supprime une photo ou une note du dossier (US-35). */
export function useSupprimerPiece(clientId: string) {
  const queryClient = useQueryClient()
  return useMutation<void, EchecApi, string>({
    mutationFn: async (pieceId) => {
      const { error, response } = await api.DELETE('/pieces/{piece_id}', {
        params: { path: { piece_id: pieceId } },
      })
      if (!response.ok) throw echec(response.status, error)
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: cleFiche(clientId) }),
  })
}

/** GET /pieces/{piece_id}/contenu : octets d'une photo de chantier authentifiée (US-35). */
export function usePhotoBlob(pieceId: string) {
  return useQuery({
    queryKey: ['pieces', 'contenu', pieceId],
    staleTime: 10 * 60 * 1000,
    queryFn: async () => {
      const { data, error } = await api.GET('/pieces/{piece_id}/contenu', {
        params: { path: { piece_id: pieceId } },
        parseAs: 'blob',
      })
      if (!data) throw new Error(messageErreur(error, 'Photo indisponible.'))
      return data
    },
  })
}
