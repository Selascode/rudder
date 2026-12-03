import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import { cleDevis } from '../m5/requetes'

export type EnvoiPrerempli = components['schemas']['EnvoiPrerempli']
export type Envoi = components['schemas']['EnvoiOut']
export type CorpsEnvoi = components['schemas']['EnvoiIn']

const cle = (id: string, quoi: 'apercu' | 'pdf' | 'envoi') => ['documents', id, quoi] as const

/** GET /devis/{id}/apercu : HTML du gabarit du PDF (E12), affiché dans une iframe isolée. */
export function useApercuDevis(id: string) {
  return useQuery({
    queryKey: cle(id, 'apercu'),
    queryFn: async () => {
      const { data, error } = await api.GET('/devis/{devis_id}/apercu', { params: { path: { devis_id: id } }, parseAs: 'text' })
      if (typeof data !== 'string') throw new Error(messageErreur(error, 'Impossible d’afficher l’aperçu du devis.'))
      return data
    },
  })
}

/**
 * GET /devis/{id}/pdf : PDF figé (RG_05), chargé dès l'ouverture de l'écran pour que
 * l'ouvrir ou le partager reste dans le geste de l'artisan (sinon bloqué par le navigateur).
 */
export function usePdfDevis(id: string) {
  return useQuery({
    queryKey: cle(id, 'pdf'),
    staleTime: Infinity, // figé : jamais régénéré une fois produit
    queryFn: async () => {
      const { data, error } = await api.GET('/devis/{devis_id}/pdf', { params: { path: { devis_id: id } }, parseAs: 'blob' })
      if (!(data instanceof Blob)) throw new Error(messageErreur(error, 'Le PDF du devis est indisponible.'))
      return data
    },
  })
}

/** GET /devis/{id}/envoi : destinataire, objet et message proposés par le serveur (E13). */
export function useEnvoiPrerempli(id: string) {
  return useQuery({
    queryKey: cle(id, 'envoi'),
    queryFn: async () => {
      const { data, error } = await api.GET('/devis/{devis_id}/envoi', { params: { path: { devis_id: id } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de préparer l’envoi du devis.'))
      return data
    },
  })
}

/** POST /devis/{id}/envoyer : décidé par l'artisan (RG_01) ; le devis passe en ENVOYE. */
export function useEnvoyerDevis(id: string) {
  const queryClient = useQueryClient()
  return useMutation<Envoi, EchecApi, CorpsEnvoi>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/devis/{devis_id}/envoyer', { params: { path: { devis_id: id } }, body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    // Succès comme échec tracé (502) : statut, dates et prérempli relus.
    onSettled: () => {
      void queryClient.invalidateQueries({ queryKey: cleDevis(id) })
      void queryClient.invalidateQueries({ queryKey: ['devis', 'liste'] })
      void queryClient.invalidateQueries({ queryKey: cle(id, 'envoi') })
    },
  })
}
