import { keepPreviousData, useInfiniteQuery, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { type EchecApi, messageErreur } from '../api/erreurs'
import { apiBo } from './api/client'
import type { components } from './api/schema'

export type PiloteResume = components['schemas']['PiloteResume']
export type PiloteDetail = components['schemas']['PiloteDetail']
export type PiloteCreation = components['schemas']['PiloteCreate']
export type ProfilEntreprise = components['schemas']['EntrepriseUpdate']
export type MetriquesPilote = components['schemas']['MetriquesPilote']
export type ImportCatalogue = components['schemas']['ImportCatalogueOut']
export type CatalogueMetierBo = components['schemas']['CatalogueMetierBoOut']
export type ResultatCatalogueMetierBo = components['schemas']['ResultatCatalogueMetierBoOut']
export type MetierCatalogueBo = CatalogueMetierBo['code']
export type EntreeJournal = components['schemas']['EntreeJournal']
export type SignalementIA = components['schemas']['SignalementIAOut']
export type FeedbackBetaBo = components['schemas']['FeedbackBetaBoOut']
export type FiltreCategorieFeedback = 'BUG' | 'UX' | 'IDEE' | 'AUTRE'
export type FiltreStatut = 'ACTIF' | 'SUSPENDU' | 'CLOTURE'
export type FiltreActeur = 'EQUIPE' | 'UTILISATEUR' | 'SYSTEME'

const echec = (statut: number, erreur: unknown): EchecApi => ({ statut, erreur })

/** Envoi d'un fichier : le schéma type le champ en texte (format binary), le corps est un FormData. */
const multipart = (fichier: File) => ({
  body: { fichier: fichier.name },
  bodySerializer: () => {
    const formulaire = new FormData()
    formulaire.append('fichier', fichier)
    return formulaire
  },
})

// --- Connexion ------------------------------------------------------------------

export function useConnexionEquipe() {
  return useMutation<components['schemas']['JetonEquipe'], EchecApi, components['schemas']['ConnexionEquipe']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await apiBo.POST('/admin/connexion', { body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
  })
}

// --- Pilotes (B01) --------------------------------------------------------------

export const CLE_PILOTES: readonly ['bo', 'pilotes'] = ['bo', 'pilotes']

export function usePilotes(statut: FiltreStatut | null, recherche: string) {
  return useQuery({
    queryKey: [...CLE_PILOTES, statut, recherche],
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/pilotes', {
        params: { query: { statut: statut ?? undefined, recherche: recherche || undefined } },
      })
      if (!data) throw new Error(messageErreur(error))
      return data
    },
    placeholderData: keepPreviousData,
  })
}

export function usePilote(id: string | null) {
  return useQuery({
    queryKey: ['bo', 'pilote', id],
    enabled: id !== null,
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/pilotes/{entreprise_id}', { params: { path: { entreprise_id: id ?? '' } } })
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}

/** Indicateurs d'usage de tous les pilotes sur 30 jours (US-48), lus par pilote dans B01. */
export function useMetriques() {
  return useQuery({
    queryKey: ['bo', 'metriques', 30],
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/metriques', { params: { query: { jours: 30 } } })
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}

/** Signalements d'erreur IA d'un pilote (US-12 : objet et commentaire, jamais de transcription). */
export function useSignalementsPilote(entrepriseId: string | null) {
  return useQuery({
    queryKey: ['bo', 'signalements', entrepriseId],
    enabled: entrepriseId !== null,
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/signalements', {
        params: { query: { entreprise_id: entrepriseId ?? undefined, limite: 20 } },
      })
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}

export function useChangerAbonnement() {
  const queryClient = useQueryClient()
  return useMutation<components['schemas']['AbonnementOut'], EchecApi, { id: string; statut: 'ACTIF' | 'SUSPENDU'; motif: string | null }>({
    mutationFn: async ({ id, statut, motif }) => {
      const { data, error, response } = await apiBo.PATCH('/admin/entreprises/{entreprise_id}/abonnement', {
        params: { path: { entreprise_id: id } },
        body: { statut, motif },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo'] }),
  })
}

export function useRenvoyerInvitation() {
  const queryClient = useQueryClient()
  return useMutation<components['schemas']['InvitationOut'], EchecApi, string>({
    mutationFn: async (id) => {
      const { data, error, response } = await apiBo.POST('/admin/pilotes/{entreprise_id}/invitation', { params: { path: { entreprise_id: id } } })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo', 'journal'] }),
  })
}

export function useCloturerPilote() {
  const queryClient = useQueryClient()
  return useMutation<components['schemas']['PiloteOut'], EchecApi, { id: string; motif: string }>({
    mutationFn: async ({ id, motif }) => {
      const { data, error, response } = await apiBo.POST('/admin/pilotes/{entreprise_id}/cloturer', {
        params: { path: { entreprise_id: id } },
        body: { motif },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo'] }),
  })
}

// --- Nouveau pilote (B02) -------------------------------------------------------

export function useCreerPilote() {
  const queryClient = useQueryClient()
  return useMutation<components['schemas']['PiloteCree'], EchecApi, PiloteCreation>({
    mutationFn: async (corps) => {
      const { data, error, response } = await apiBo.POST('/admin/pilotes', { body: corps })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo'] }),
  })
}

export function useDeposerLogoPilote() {
  return useMutation<components['schemas']['PiloteOut'], EchecApi, { id: string; fichier: File }>({
    mutationFn: async ({ id, fichier }) => {
      const { data, error, response } = await apiBo.PUT('/admin/pilotes/{entreprise_id}/logo', {
        params: { path: { entreprise_id: id } },
        ...multipart(fichier),
      })
      if (!data) throw echec(response.status, error)
      return data
    },
  })
}

export function useImporterCatalogue() {
  const queryClient = useQueryClient()
  return useMutation<ImportCatalogue, EchecApi, { id: string; fichier: File }>({
    mutationFn: async ({ id, fichier }) => {
      const { data, error, response } = await apiBo.POST('/admin/pilotes/{entreprise_id}/catalogue', {
        params: { path: { entreprise_id: id } },
        ...multipart(fichier),
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo'] }),
  })
}

export function useMetiersCatalogueBo() {
  return useQuery({
    queryKey: ['bo', 'catalogue', 'metiers'],
    staleTime: Number.POSITIVE_INFINITY,
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/catalogue/metiers')
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}

export function useChargerCatalogueMetierPilote() {
  const queryClient = useQueryClient()
  return useMutation<ResultatCatalogueMetierBo, EchecApi, { id: string; metier: MetierCatalogueBo }>({
    mutationFn: async ({ id, metier }) => {
      const { data, error, response } = await apiBo.POST('/admin/pilotes/{entreprise_id}/catalogue-metier', {
        params: { path: { entreprise_id: id } },
        body: { metier },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo'] }),
  })
}

// --- Journal (B03) --------------------------------------------------------------

export const TAILLE_PAGE_JOURNAL = 50

export function useJournal(acteur: FiltreActeur | null, q = '') {
  const terme = q.trim()
  return useInfiniteQuery({
    queryKey: ['bo', 'journal', acteur, terme],
    // '' : première page (pas de borne `avant`).
    initialPageParam: '',
    queryFn: async ({ pageParam }) => {
      const { data, error } = await apiBo.GET('/admin/journal', {
        params: {
          query: {
            acteur_type: acteur ?? undefined,
            q: terme || undefined,
            avant: pageParam || undefined,
            limite: TAILLE_PAGE_JOURNAL,
          },
        },
      })
      if (!data) throw new Error(messageErreur(error))
      return data
    },
    // Pagination par horodatage : la page suivante commence avant la dernière entrée lue.
    getNextPageParam: (page) => (page.length < TAILLE_PAGE_JOURNAL ? undefined : page.at(-1)?.horodatage),
  })
}

/** Export CSV (`text/csv`) aux filtres de l'écran, téléchargé par le navigateur. */
export function useExporterJournal() {
  return useMutation<Blob, Error, { acteur: FiltreActeur | null; q?: string } | FiltreActeur | null>({
    mutationFn: async (entree) => {
      const acteur = typeof entree === 'object' && entree !== null ? entree.acteur : entree
      const q = typeof entree === 'object' && entree !== null ? entree.q?.trim() : undefined
      const { data, error } = await apiBo.GET('/admin/journal/export', {
        params: { query: { acteur_type: acteur ?? undefined, q: q || undefined } },
        parseAs: 'blob',
      })
      if (!data) throw new Error(messageErreur(error, 'L’export n’a pas abouti. Réessayez.'))
      return data
    },
  })
}

export function useContacterPilote() {
  const queryClient = useQueryClient()
  return useMutation<components['schemas']['ContacterPiloteOut'], EchecApi, { id: string; objet: string; message: string }>({
    mutationFn: async ({ id, objet, message }) => {
      const { data, error, response } = await apiBo.POST('/admin/pilotes/{entreprise_id}/contacter', {
        params: { path: { entreprise_id: id } },
        body: { objet, message },
      })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo', 'journal'] }),
  })
}

export function useNotificationsBo() {
  return useQuery({
    queryKey: ['bo', 'notifications'],
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/notifications')
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}

export function useMarquerNotificationsLues() {
  const queryClient = useQueryClient()
  return useMutation<void, EchecApi, void>({
    mutationFn: async () => {
      const { error, response } = await apiBo.POST('/admin/notifications/lues')
      if (!response.ok) throw echec(response.status, error)
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo', 'notifications'] }),
  })
}

export function useMembresBo() {
  return useQuery({
    queryKey: ['bo', 'membres'],
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/membres')
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}

export function useModifierMonProfilBo() {
  const queryClient = useQueryClient()
  return useMutation<components['schemas']['MembreOut'], EchecApi, components['schemas']['ProfilEquipeUpdate']>({
    mutationFn: async (body) => {
      const { data, error, response } = await apiBo.PATCH('/admin/moi', { body })
      if (!data) throw echec(response.status, error)
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo', 'membres'] }),
  })
}

export function useDesactiverMembreBo() {
  const queryClient = useQueryClient()
  return useMutation<void, EchecApi, string>({
    mutationFn: async (membreId) => {
      const { error, response } = await apiBo.POST('/admin/membres/{membre_id}/desactiver', {
        params: { path: { membre_id: membreId } },
      })
      if (!response.ok) throw echec(response.status, error)
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ['bo', 'membres'] }),
  })
}

export function useFeedbacksBeta(categorie: FiltreCategorieFeedback | null) {
  return useQuery({
    queryKey: ['bo', 'feedbacks', categorie],
    queryFn: async () => {
      const { data, error } = await apiBo.GET('/admin/feedbacks', {
        params: { query: { categorie: categorie ?? undefined, limite: 100 } },
      })
      if (!data) throw new Error(messageErreur(error))
      return data
    },
  })
}
