import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import { type EchecApi, messageErreur } from '../api/erreurs'
import type { components } from '../api/schema'
import { LIMITE_LISTE } from '../listes'
import type { Devis, Statut } from './devis'

type Creation = components['schemas']['DevisCreate']
type MiseAJour = components['schemas']['DevisUpdate']
type CreationLigne = components['schemas']['LigneCreate']
type MiseAJourLigne = components['schemas']['LigneUpdate']

const CLE = ['devis'] as const
export const cleDevis = (id: string) => [...CLE, 'fiche', id] as const
const echec = (statut: number, erreur: unknown): EchecApi => ({ statut, erreur })

/** Filtre de la liste (D06) : un statut, ou les archivés (qui gardent leur dernier statut). */
export type FiltreDevis = 'TOUS' | 'ARCHIVES' | Statut

/** GET /devis page par page (200 par page) : dernière version de chaque dossier (DEC-031). */
export function usePagesDevis({ q, filtre }: { q: string; filtre: FiltreDevis }) {
  return useInfiniteQuery({
    queryKey: [...CLE, 'liste', { q, filtre }],
    placeholderData: keepPreviousData, // pas d'écran vide entre deux frappes
    initialPageParam: 0,
    queryFn: async ({ pageParam }) => {
      const statut = filtre === 'TOUS' || filtre === 'ARCHIVES' ? undefined : filtre
      const { data, error } = await api.GET('/devis', {
        params: { query: { q: q || undefined, statut, archives: filtre === 'ARCHIVES', decalage: pageParam } },
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger vos devis.'))
      return data
    },
    getNextPageParam: (page, pages) => (page.length === LIMITE_LISTE ? pages.length * LIMITE_LISTE : undefined),
  })
}

/** GET /devis/compteurs (accueil E07) : devis à valider et prix à renseigner, sans plafond. */
export function useCompteursDevis(actif: boolean) {
  return useQuery({
    enabled: actif,
    queryKey: [...CLE, 'compteurs'],
    refetchOnMount: 'always', // relu à chaque retour sur l'accueil : jamais un chiffre périmé
    queryFn: async () => {
      const { data, error } = await api.GET('/devis/compteurs')
      if (!data) throw new Error(messageErreur(error, 'Impossible de compter vos devis.'))
      return data
    },
  })
}

/** GET /devis/{id} : lignes, totaux calculés par le serveur (RG_03) et blocages de validation. */
export function useDevis(id: string) {
  return useQuery({
    queryKey: cleDevis(id),
    queryFn: async () => {
      const { data, error } = await api.GET('/devis/{devis_id}', { params: { path: { devis_id: id } } })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger le devis.'))
      return data
    },
  })
}

/** Après chaque écriture : le devis renvoyé par l'API remplace le cache, la liste est relue. */
function useApresEcriture() {
  const queryClient = useQueryClient()
  return (devis: Devis) => {
    queryClient.setQueryData(cleDevis(devis.id), devis)
    void queryClient.invalidateQueries({ queryKey: [...CLE, 'liste'] })
  }
}

/** POST /devis : brouillon manuel (US-16), avec client et lignes du catalogue en option. */
export function useCreerDevis() {
  const apres = useApresEcriture()
  return useMutation<Devis, EchecApi, Creation>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/devis', { body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

/** PATCH /devis/{id} : client, chantier, objet, remise globale… (brouillon seulement). */
export function useModifierDevis(id: string) {
  const apres = useApresEcriture()
  return useMutation<Devis, EchecApi, MiseAJour>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.PATCH('/devis/{devis_id}', { params: { path: { devis_id: id } }, body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

/**
 * POST /devis/{id}/lignes, une ligne après l'autre (ordre gardé). Le dernier devis renvoyé
 * porte toutes les lignes et les totaux recalculés.
 */
export function useAjouterLignes(id: string) {
  const apres = useApresEcriture()
  return useMutation<Devis, EchecApi, CreationLigne[]>({
    mutationFn: async (lignes) => {
      let devis: Devis | undefined
      for (const corps of lignes) {
        const { data, error, response } = await api.POST('/devis/{devis_id}/lignes', { params: { path: { devis_id: id } }, body: corps })
        if (!data) throw echec(response.status, error)
        devis = data
      }
      if (!devis) throw echec(422, { detail: 'Aucune ligne à ajouter.' })
      return devis
    },
    onSuccess: apres,
  })
}

/** Ligne enregistrée ; `avertissement` si l'ajout au catalogue demandé a échoué ensuite. */
export interface LigneEnregistree {
  devis: Devis
  avertissement: string | null
}

/**
 * Enregistrement d'une ligne (E10 bis) : création ou modification, puis, si demandé, ajout de
 * la ligne au catalogue (US-17). Un refus du catalogue (désignation déjà prise…) n'annule pas
 * la ligne, déjà enregistrée : il revient en avertissement, sans quoi un nouvel essai
 * créerait la ligne en double.
 */
export function useEnregistrerLigne(id: string) {
  const apres = useApresEcriture()
  const queryClient = useQueryClient()
  return useMutation<LigneEnregistree, EchecApi, { ligneId: string | null; corps: CreationLigne & MiseAJourLigne; auCatalogue: boolean }>({
    mutationFn: async ({ ligneId, corps, auCatalogue }) => {
      const ecrite = ligneId
        ? await api.PATCH('/devis/{devis_id}/lignes/{ligne_id}', { params: { path: { devis_id: id, ligne_id: ligneId } }, body: corps })
        : await api.POST('/devis/{devis_id}/lignes', { params: { path: { devis_id: id } }, body: corps })
      if (!ecrite.data) throw echec(ecrite.response.status, ecrite.error)
      // Nouvelle ligne : la dernière du devis (ordre = max + 1 côté serveur).
      const cible = ligneId ?? ecrite.data.lignes.at(-1)?.id
      if (!auCatalogue || !cible) return { devis: ecrite.data, avertissement: null }
      const { data, error } = await api.POST('/devis/{devis_id}/lignes/{ligne_id}/catalogue', { params: { path: { devis_id: id, ligne_id: cible } } })
      if (data) return { devis: data, avertissement: null }
      return { devis: ecrite.data, avertissement: `Ligne enregistrée, mais pas ajoutée au catalogue : ${messageErreur(error)}` }
    },
    onSuccess: ({ devis, avertissement }, { auCatalogue }) => {
      apres(devis)
      if (auCatalogue && !avertissement) void queryClient.invalidateQueries({ queryKey: ['prestations'] })
    },
  })
}

export function useSupprimerLigne(id: string) {
  const apres = useApresEcriture()
  return useMutation<Devis, EchecApi, string>({
    mutationFn: async (ligneId) => {
      const { data, error, response } = await api.DELETE('/devis/{devis_id}/lignes/{ligne_id}', { params: { path: { devis_id: id, ligne_id: ligneId } } })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

/** Transitions du cycle de vie (RG_01, RG_05) : chacune est une action explicite de l'artisan. */
export type ActionDevis = 'valider' | 'nouvelle-version' | 'dupliquer' | 'accepter' | 'refuser' | 'archiver'

const CHEMINS = {
  valider: '/devis/{devis_id}/valider',
  'nouvelle-version': '/devis/{devis_id}/nouvelle-version',
  dupliquer: '/devis/{devis_id}/dupliquer',
  accepter: '/devis/{devis_id}/accepter',
  refuser: '/devis/{devis_id}/refuser',
  archiver: '/devis/{devis_id}/archiver',
} as const satisfies Record<ActionDevis, string>

/** POST /devis/{id}/<action> ; renvoie le devis obtenu (nouvelle version ou copie : autre id). */
export function useActionDevis(id: string) {
  const apres = useApresEcriture()
  return useMutation<Devis, EchecApi, ActionDevis>({
    mutationFn: async (action) => {
      const { data, error, response } = await api.POST(CHEMINS[action], { params: { path: { devis_id: id } } })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

/** POST /devis/{id}/refuser avec motif facultatif (US-32, E15 bis). */
export function useRefuserDevis(id: string) {
  const apres = useApresEcriture()
  return useMutation<Devis, EchecApi, string | null>({
    mutationFn: async (motif) => {
      const { data, error, response } = await api.POST('/devis/{devis_id}/refuser', {
        params: { path: { devis_id: id } },
        body: motif?.trim() ? { motif: motif.trim() } : {},
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: apres,
  })
}

/** POST /devis/{id}/copie-acceptee : envoie au client la copie PDF confirmée (E15). */
export function useEnvoyerCopieAcceptee(id: string) {
  return useMutation<components['schemas']['CopieAccepteeOut'], EchecApi, string | null>({
    mutationFn: async (destinataire) => {
      const { data, error, response } = await api.POST('/devis/{devis_id}/copie-acceptee', {
        params: { path: { devis_id: id } },
        body: destinataire?.trim() ? { destinataire: destinataire.trim() } : {},
      })
      if (!data) throw echec(response.status, error)
      return data
    },
  })
}

/** GET /devis/{id}/suggestions-oublis (US-21, RG_02 : prix catalogue ou null). */
export function useSuggestionsOublis(id: string, actif: boolean) {
  return useQuery({
    enabled: actif,
    queryKey: [...CLE, 'suggestions-oublis', id],
    queryFn: async () => {
      const { data, error } = await api.GET('/devis/{devis_id}/suggestions-oublis', {
        params: { path: { devis_id: id } },
      })
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger les suggestions.'))
      return data
    },
  })
}

/** DELETE /devis/{id} : brouillon seulement (un devis validé s'archive, US-20). */
export function useSupprimerDevis(id: string) {
  const queryClient = useQueryClient()
  return useMutation<void, EchecApi, void>({
    mutationFn: async () => {
      const { error, response } = await api.DELETE('/devis/{devis_id}', { params: { path: { devis_id: id } } })
      if (!response.ok) throw echec(response.status, error)
    },
    onSuccess: () => {
      queryClient.removeQueries({ queryKey: cleDevis(id) })
      void queryClient.invalidateQueries({ queryKey: [...CLE, 'liste'] })
    },
  })
}
