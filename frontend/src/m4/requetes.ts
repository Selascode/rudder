import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import type { Chantier, FicheClient, TypeClient } from './clients'

type CreationClient = components['schemas']['ClientCreate']
type MiseAJourClient = components['schemas']['ClientUpdate']
type CreationChantier = components['schemas']['ChantierCreate']
type MiseAJourChantier = components['schemas']['ChantierUpdate']

const CLE = ['clients'] as const
const cleFiche = (id: string) => [...CLE, 'fiche', id] as const
const echec = (statut: number, erreur: unknown): EchecApi => ({ statut, erreur })

/** GET /clients : recherche sur le nom, filtre par type, actifs seulement (200 au plus). */
export function useClients({ q = '', type }: { q?: string; type?: TypeClient } = {}) {
  return useQuery({
    queryKey: [...CLE, 'liste', { q, type }],
    placeholderData: keepPreviousData, // pas d'écran vide entre deux frappes
    queryFn: async () => {
      const { data, error } = await api.GET('/clients', { params: { query: { q: q || undefined, type_client: type } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger vos clients.'))
      return data
    },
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

/** GET /clients/{id} : coordonnées et chantiers actifs (E19). */
export function useClient(id: string) {
  return useQuery({
    queryKey: cleFiche(id),
    queryFn: async () => {
      const { data, error } = await api.GET('/clients/{client_id}', { params: { path: { client_id: id } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger la fiche client.'))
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
