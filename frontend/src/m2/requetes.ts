import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import type { Demande } from './file'

export type DemandeDetail = components['schemas']['DemandeDetail']
export type StatutDemande = Demande['statut']
export type ObjetSignalement = components['schemas']['SignalementCreate']['objet']
export type SignalementOut = components['schemas']['SignalementOut']

export const OBJETS_SIGNALEMENT: ReadonlyArray<{ valeur: ObjetSignalement; libelle: string }> = [
  { valeur: 'TRANSCRIPTION', libelle: 'Transcription erronée' },
  { valeur: 'LIGNES', libelle: 'Lignes manquantes ou en trop' },
  { valeur: 'QUANTITE', libelle: 'Quantité ou unité fausse' },
  { valeur: 'CATALOGUE', libelle: 'Prestation du catalogue non reconnue' },
  { valeur: 'CLIENT_ADRESSE', libelle: 'Client ou adresse mal compris' },
  { valeur: 'AUTRE', libelle: 'Autre problème' },
]

export const CLE_DEMANDES = ['demandes'] as const
const cleDemande = (id: string) => [...CLE_DEMANDES, 'fiche', id] as const

/** Traitement terminé (dans un sens ou dans l'autre) : plus rien à attendre du worker. */
export const estTerminee = (statut: StatutDemande) => statut === 'PRET' || statut === 'ERREUR'

/** Intervalle de relecture d'une demande en cours de traitement (US-09). */
export const RELECTURE_MS = 2000

/** GET /demandes : 50 dictées les plus récentes, relues tant que l'une est en cours. */
export function useDemandes() {
  return useQuery({
    queryKey: [...CLE_DEMANDES, 'liste'],
    queryFn: async () => {
      const { data, error } = await api.GET('/demandes')
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger vos dictées.'))
      return data
    },
    refetchInterval: (query) => (query.state.data?.some((d) => !estTerminee(d.statut)) ? RELECTURE_MS : false),
  })
}

/** GET /demandes/{id} : relue toutes les 2 s jusqu'à « Prêt à valider » ou « Erreur ». */
export function useDemande(id: string) {
  return useQuery({
    queryKey: cleDemande(id),
    queryFn: async () => {
      const { data, error } = await api.GET('/demandes/{demande_id}', { params: { path: { demande_id: id } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de suivre cette dictée.'))
      return data
    },
    refetchInterval: (query) => (query.state.data && estTerminee(query.state.data.statut) ? false : RELECTURE_MS),
  })
}

/** POST /demandes/{id}/reessayer (US-09) : la dictée en erreur repart dans la file. */
export function useReessayer(id: string) {
  const queryClient = useQueryClient()
  return useMutation<DemandeDetail, EchecApi>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/demandes/{demande_id}/reessayer', { params: { path: { demande_id: id } } })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (demande) => {
      queryClient.setQueryData(cleDemande(id), demande)
      void queryClient.invalidateQueries({ queryKey: [...CLE_DEMANDES, 'liste'] })
    },
  })
}

/** POST /demandes/{id}/notification-vue (US-11) : acquitte le bandeau in-app. */
export function useMarquerNotificationVue() {
  const queryClient = useQueryClient()
  return useMutation<Demande, EchecApi, string>({
    mutationFn: async (id) => {
      const { data, error, response } = await api.POST('/demandes/{demande_id}/notification-vue', {
        params: { path: { demande_id: id } },
      })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (maj) => {
      queryClient.setQueryData<Demande[] | undefined>([...CLE_DEMANDES, 'liste'], (liste) =>
        liste?.map((d) => (d.id === maj.id ? maj : d)),
      )
    },
  })
}

/** POST /demandes/{id}/signalements (US-12) : signale une erreur IA à l'équipe. */
export function useSignalerDictee(id: string) {
  const queryClient = useQueryClient()
  return useMutation<SignalementOut, EchecApi, components['schemas']['SignalementCreate']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/demandes/{demande_id}/signalements', {
        params: { path: { demande_id: id } },
        body: corps,
      })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: cleDemande(id) })
    },
  })
}

/** GET /demandes/{id}/audio (US-13) : audio de la dictée vocale (tant que < 7 jours). */
export function useAudioDemande(id: string, actif: boolean) {
  return useQuery({
    queryKey: [...CLE_DEMANDES, 'audio', id],
    enabled: actif && Boolean(id),
    staleTime: 5 * 60 * 1000,
    queryFn: async () => {
      const { data, error } = await api.GET('/demandes/{demande_id}/audio', {
        params: { path: { demande_id: id } },
        parseAs: 'blob',
      })
      if (!data) throw new Error(messageErreur(error, 'Audio indisponible ou déjà effacé.'))
      return data
    },
  })
}
