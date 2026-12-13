import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'

export type FactureResume = components['schemas']['FactureResume']
export type FactureDetail = components['schemas']['FactureDetail']
export type CompteursFactures = components['schemas']['CompteursFactures']
export type TypeFacture = FactureDetail['type_facture']
export type StatutFacture = FactureDetail['statut']
export type PdpStatut = FactureDetail['pdp_statut']
export type ModeReglement = components['schemas']['ReglementCreate']['mode_reglement']

const CLE = ['factures'] as const
const cleFacture = (id: string) => [...CLE, 'fiche', id] as const
const echec = (statut: number, erreur: unknown): EchecApi => ({ statut, erreur })

export function useFactures({ q = '', statut }: { q?: string; statut?: StatutFacture } = {}) {
  return useQuery<FactureResume[]>({
    queryKey: [...CLE, 'liste', { q, statut }],
    placeholderData: keepPreviousData,
    queryFn: async () => {
      const { data, error } = await api.GET('/factures', {
        params: { query: { q: q || undefined, statut: statut || undefined } },
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger vos factures.'))
      return data
    },
  })
}

export function useCompteursFactures(actif = true) {
  return useQuery<CompteursFactures>({
    enabled: actif,
    queryKey: [...CLE, 'compteurs'],
    refetchOnMount: 'always',
    queryFn: async () => {
      const { data, error } = await api.GET('/factures/compteurs')
      if (!data) throw new Error(messageErreur(error, 'Impossible de compter vos factures.'))
      return data
    },
  })
}

export function useFacture(id: string) {
  return useQuery<FactureDetail>({
    enabled: Boolean(id),
    queryKey: cleFacture(id),
    queryFn: async () => {
      const { data, error } = await api.GET('/factures/{facture_id}', {
        params: { path: { facture_id: id } },
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger la facture.'))
      return data
    },
  })
}

function useApresEcriture() {
  const queryClient = useQueryClient()
  return (facture: FactureDetail) => {
    queryClient.setQueryData(cleFacture(facture.id), facture)
    void queryClient.invalidateQueries({ queryKey: [...CLE, 'liste'] })
    void queryClient.invalidateQueries({ queryKey: [...CLE, 'compteurs'] })
  }
}

export function useCreerFacture() {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, components['schemas']['FactureCreate']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/factures', { body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useCreerFactureDepuisDevis(devisId: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, components['schemas']['FactureDepuisDevisCreate']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/factures/depuis-devis/{devis_id}', {
        params: { path: { devis_id: devisId } },
        body: corps,
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useModifierFacture(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, components['schemas']['FactureUpdate']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.PATCH('/factures/{facture_id}', {
        params: { path: { facture_id: id } },
        body: corps,
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useSupprimerFacture(id: string) {
  const queryClient = useQueryClient()
  return useMutation<void, EchecApi, void>({
    mutationFn: async () => {
      const { error, response } = await api.DELETE('/factures/{facture_id}', {
        params: { path: { facture_id: id } },
      })
      if (!response.ok) throw echec(response.status, error)
    },
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: cleFacture(id) })
      void queryClient.invalidateQueries({ queryKey: [...CLE, 'liste'] })
      void queryClient.invalidateQueries({ queryKey: [...CLE, 'compteurs'] })
    },
  })
}

export function useAjouterLigneFacture(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, components['schemas']['LigneFactureCreate']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/factures/{facture_id}/lignes', {
        params: { path: { facture_id: id } },
        body: corps,
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useSupprimerLigneFacture(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, string>({
    mutationFn: async (ligneId) => {
      const { data, error, response } = await api.DELETE('/factures/{facture_id}/lignes/{ligne_id}', {
        params: { path: { facture_id: id, ligne_id: ligneId } },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useEmettreFacture(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, void>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/factures/{facture_id}/emettre', {
        params: { path: { facture_id: id } },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useEnvoyerFacture(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, components['schemas']['FactureEnvoyerIn']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/factures/{facture_id}/envoyer', {
        params: { path: { facture_id: id } },
        body: corps,
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useEnregistrerReglement(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, components['schemas']['ReglementCreate']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/factures/{facture_id}/reglements', {
        params: { path: { facture_id: id } },
        body: corps,
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useCreerAvoir(id: string) {
  const queryClient = useQueryClient()
  return useMutation<FactureDetail, EchecApi, void>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/factures/{facture_id}/avoir', {
        params: { path: { facture_id: id } },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: (avoir) => {
      queryClient.setQueryData(cleFacture(avoir.id), avoir)
      void queryClient.invalidateQueries({ queryKey: [...CLE, 'liste'] })
      void queryClient.invalidateQueries({ queryKey: [...CLE, 'compteurs'] })
    },
  })
}

export function useTransmettrePdp(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, void>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/factures/{facture_id}/transmettre-pdp', {
        params: { path: { facture_id: id } },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useSynchroniserPdp(id: string) {
  const apres = useApresEcriture()
  return useMutation<FactureDetail, EchecApi, void>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/factures/{facture_id}/synchroniser-pdp', {
        params: { path: { facture_id: id } },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

export function useTelechargerFacturePdf(id: string) {
  return useMutation<Blob, Error, void>({
    mutationFn: async () => {
      const { data, error } = await api.GET('/factures/{facture_id}/pdf', {
        params: { path: { facture_id: id } },
        parseAs: 'blob',
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de télécharger le PDF Factur-X.'))
      return data
    },
  })
}

export function useTelechargerFactureXml(id: string) {
  return useMutation<Blob, Error, void>({
    mutationFn: async () => {
      const { data, error } = await api.GET('/factures/{facture_id}/xml', {
        params: { path: { facture_id: id } },
        parseAs: 'blob',
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de télécharger le XML Factur-X.'))
      return data
    },
  })
}
