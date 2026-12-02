import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import type { components } from '../api/schema'
import { messageErreur } from '../api/erreurs'

export const CLE_MOI = ['moi'] as const

/** Utilisateur et entreprise courants (GET /me). */
export async function chargerMoi() {
  const { data, error } = await api.GET('/me')
  if (!data) throw new Error(messageErreur(error))
  return data
}

export function useMoi() {
  return useQuery({ queryKey: CLE_MOI, queryFn: chargerMoi })
}

export type MiseAJourEntreprise = components['schemas']['EntrepriseUpdate']
export type Entreprise = components['schemas']['EntrepriseOut']

/** Erreur de PATCH /entreprise : statut HTTP et corps (detail) pour l'affichage par champ. */
export interface EchecApi {
  statut: number
  erreur: unknown
}

/** PATCH /entreprise (mise à jour partielle) ; met à jour le cache de GET /me. */
export function useModifierEntreprise() {
  const queryClient = useQueryClient()
  return useMutation<Entreprise, EchecApi, MiseAJourEntreprise>({
    mutationFn: async (champs) => {
      const { data, error, response } = await api.PATCH('/entreprise', { body: champs })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (entreprise) => {
      queryClient.setQueryData(CLE_MOI, (moi: { utilisateur: unknown; entreprise: Entreprise } | undefined) => (moi ? { ...moi, entreprise } : moi))
    },
  })
}

/**
 * Version du document d'information auquel se rapporte le consentement à la dictée :
 * celle de la politique de confidentialité (backend, m1_auth/constants.py,
 * POLITIQUE_CONFIDENTIALITE_VERSION). À tenir alignée tant que l'API ne l'expose pas (DEC-016).
 */
export const VERSION_TRAITEMENT_VOCAL = '2026-11'

export type Consentement = components['schemas']['ConsentementOut']
export const CLE_CONSENTEMENTS = ['consentements'] as const

/** Consentements de l'utilisateur (GET /consentements, plus récent en premier). */
export function useConsentements() {
  return useQuery({
    queryKey: CLE_CONSENTEMENTS,
    queryFn: async () => {
      const { data, error } = await api.GET('/consentements')
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}

/** Dernier consentement actif (non révoqué) d'un type donné. */
export const consentementActif = (liste: Consentement[] | undefined, type: Consentement['type_consentement']) =>
  liste?.find((c) => c.type_consentement === type && c.revoque_le === null)

/** POST /consentements pour le traitement de la voix par l'IA (US-42). */
export function useAccepterDictee() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST('/consentements', {
        body: { type_consentement: 'TRAITEMENT_VOCAL_IA', version_document: VERSION_TRAITEMENT_VOCAL },
      })
      if (!data) throw new Error(messageErreur(error))
      return data
    },
    onSuccess: (cree) => {
      // Cache mis à jour tout de suite : /devis/nouveau ne doit pas relire un état périmé
      // et renvoyer vers E27 ; la relecture serveur suit.
      queryClient.setQueryData<Consentement[]>(CLE_CONSENTEMENTS, (liste) => [cree, ...(liste ?? [])])
      void queryClient.invalidateQueries({ queryKey: CLE_CONSENTEMENTS })
    },
  })
}
