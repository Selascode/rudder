import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { api } from '../api/client'
import type { components } from '../api/schema'
import { type EchecApi, messageErreur } from '../api/erreurs'

export const CLE_MOI = ['moi'] as const
export type Moi = components['schemas']['MeOut']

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
export type Utilisateur = components['schemas']['UtilisateurOut']

/** Erreur de PATCH /entreprise : statut HTTP et corps (detail) pour l'affichage par champ. */
export type { EchecApi }

/** PATCH /me/preferences (US-11) : active/désactive les e-mails de fin de dictée. */
export function useModifierPreferences() {
  const queryClient = useQueryClient()
  return useMutation<Utilisateur, EchecApi, components['schemas']['PreferencesUpdate']>({
    mutationFn: async (champs) => {
      const { data, error, response } = await api.PATCH('/me/preferences', { body: champs })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (utilisateur) => {
      queryClient.setQueryData<Moi | undefined>(CLE_MOI, (moi) => (moi ? { ...moi, utilisateur } : moi))
    },
  })
}

/** GET /me/export (US-46) : télécharge l'archive ZIP des données de l'entreprise. */
export function useExporterDonnees() {
  return useMutation<Blob, Error, void>({
    mutationFn: async () => {
      const { data, error } = await api.GET('/me/export', { parseAs: 'blob' })
      if (!data) throw new Error(messageErreur(error, 'Impossible de préparer l’export.'))
      return data
    },
  })
}

/** POST /me/cloturer (US-46) : clôture et anonymisation irréversible du compte. */
export function useCloturerCompte() {
  return useMutation<components['schemas']['MessageResponse'], EchecApi, components['schemas']['ClotureCompteRequest']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/me/cloturer', { body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
  })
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
    onSuccess: (entreprise) => majEntreprise(queryClient, entreprise),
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

/**
 * Versions des CGU et de la politique de confidentialité (backend, m1_auth/constants.py,
 * CGU_VERSION et POLITIQUE_CONFIDENTIALITE_VERSION), à tenir alignées (DEC-016).
 */
export const VERSION_CGU = '2026-11'
export const VERSION_POLITIQUE = '2026-11'

/**
 * CGU et politique de confidentialité acceptées (US-42). Faux pour un compte pilote créé par
 * l'équipe (US-47) tant que l'artisan ne les a pas acceptées à sa première connexion.
 */
export const conditionsAcceptees = (liste: Consentement[] | undefined) =>
  consentementActif(liste, 'CGU') !== undefined && consentementActif(liste, 'POLITIQUE_CONFIDENTIALITE') !== undefined

/**
 * Acceptation des CGU puis de la politique de confidentialité (première connexion, US-42).
 * Seuls les consentements manquants sont envoyés, et chacun entre au cache dès sa création :
 * après un échec partiel, un nouvel essai n'enregistre pas deux fois le même.
 */
export function useAccepterConditions() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const documents: Array<[components['schemas']['ConsentementCreate']['type_consentement'], string]> = [
        ['CGU', VERSION_CGU],
        ['POLITIQUE_CONFIDENTIALITE', VERSION_POLITIQUE],
      ]
      for (const [type, version] of documents) {
        if (consentementActif(queryClient.getQueryData<Consentement[]>(CLE_CONSENTEMENTS), type)) continue
        const { data, error } = await api.POST('/consentements', { body: { type_consentement: type, version_document: version } })
        if (!data) throw new Error(messageErreur(error, 'L’enregistrement n’a pas abouti. Réessayez.'))
        queryClient.setQueryData<Consentement[]>(CLE_CONSENTEMENTS, (liste) => [data, ...(liste ?? [])])
      }
    },
    onSettled: () => void queryClient.invalidateQueries({ queryKey: CLE_CONSENTEMENTS }),
  })
}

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

/**
 * POST /consentements/TRAITEMENT_VOCAL_IA/retrait (RGPD art. 7.3) : l'API renvoie la liste à
 * jour, qui remplace le cache ; la porte de la dictée renvoie alors vers E27.
 */
export function useRetirerDictee() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      const { data, error } = await api.POST('/consentements/TRAITEMENT_VOCAL_IA/retrait')
      if (!data) throw new Error(messageErreur(error, 'Le retrait n’a pas abouti. Réessayez.'))
      return data
    },
    onSuccess: (liste) => queryClient.setQueryData<Consentement[]>(CLE_CONSENTEMENTS, liste),
  })
}

/** Contrôles avant envoi (l'API refait les siens sur le contenu du fichier, DEC-034). */
export const LOGO_TAILLE_MAX = 2 * 1024 * 1024
const LOGO_TYPES = ['image/png', 'image/jpeg']

/** Message de refus d'un logo choisi, ou null s'il peut être envoyé. Type vide : l'API tranche. */
export function refusLogo(fichier: Pick<File, 'size' | 'type'>): string | null {
  if (fichier.type && !LOGO_TYPES.includes(fichier.type)) return 'Format non pris en charge : PNG ou JPG uniquement.'
  if (fichier.size > LOGO_TAILLE_MAX) return 'Logo trop lourd : 2 Mo maximum.'
  return null
}

function majEntreprise(queryClient: ReturnType<typeof useQueryClient>, entreprise: Entreprise) {
  queryClient.setQueryData(CLE_MOI, (moi: { utilisateur: unknown; entreprise: Entreprise } | undefined) => (moi ? { ...moi, entreprise } : moi))
}

/**
 * PUT /entreprise/logo (US-04). Le schéma OpenAPI type le fichier en `string` (format
 * binary) : le corps réellement envoyé est le FormData produit par `bodySerializer`.
 */
export function useDeposerLogo() {
  const queryClient = useQueryClient()
  return useMutation<Entreprise, EchecApi, File>({
    mutationFn: async (fichier) => {
      const { data, error, response } = await api.PUT('/entreprise/logo', {
        body: { fichier: fichier.name },
        bodySerializer: () => {
          const formulaire = new FormData()
          formulaire.append('fichier', fichier)
          return formulaire
        },
      })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (entreprise) => majEntreprise(queryClient, entreprise),
  })
}

/** DELETE /entreprise/logo : le profil n'a plus de logo (les devis validés gardent le leur). */
export function useRetirerLogo() {
  const queryClient = useQueryClient()
  return useMutation<Entreprise, EchecApi, void>({
    mutationFn: async () => {
      const { data, error, response } = await api.DELETE('/entreprise/logo')
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (entreprise) => majEntreprise(queryClient, entreprise),
  })
}

const enDataUrl = (blob: Blob) =>
  new Promise<string>((resoudre, rejeter) => {
    const lecteur = new FileReader()
    lecteur.onload = () => (typeof lecteur.result === 'string' ? resoudre(lecteur.result) : rejeter(new Error('Lecture du logo impossible.')))
    lecteur.onerror = () => rejeter(new Error('Lecture du logo impossible.'))
    lecteur.readAsDataURL(blob)
  })

/**
 * Aperçu du logo (GET /entreprise/logo, session requise : pas de lien direct vers le
 * stockage). Rendu en data URL : rien à libérer. La clé S3 change à chaque dépôt, d'où
 * une requête par clé, jamais périmée.
 */
export function useApercuLogo(cle: string | null) {
  return useQuery({
    queryKey: ['logo', cle],
    enabled: cle !== null,
    staleTime: Infinity,
    queryFn: async () => {
      const { data, error } = await api.GET('/entreprise/logo', { parseAs: 'blob' })
      if (!data) throw new Error(messageErreur(error, 'Impossible d’afficher le logo.'))
      return enDataUrl(data)
    },
  })
}

export const DOCUMENT_SCAN_TAILLE_MAX = 5 * 1024 * 1024
const DOCUMENT_SCAN_TYPES = ['image/png', 'image/jpeg', 'application/pdf']

export function refusDocumentScan(fichier: Pick<File, 'size' | 'type'>): string | null {
  if (fichier.type && !DOCUMENT_SCAN_TYPES.includes(fichier.type)) {
    return 'Format non pris en charge : PNG, JPG ou PDF uniquement.'
  }
  if (fichier.size > DOCUMENT_SCAN_TAILLE_MAX) return 'Document trop lourd : 5 Mo maximum.'
  return null
}

export type ResultatScanAttestation = components['schemas']['ScanAttestationOut']
export type ResultatScanRib = components['schemas']['ScanRibOut']

/** POST /entreprise/scan-attestation (E04, RG_01 : préremplit le formulaire sans enregistrer). */
export function useScannerAttestation() {
  return useMutation<ResultatScanAttestation, EchecApi, File>({
    mutationFn: async (fichier) => {
      const { data, error, response } = await api.POST('/entreprise/scan-attestation', {
        body: { fichier: fichier.name },
        bodySerializer: () => {
          const formulaire = new FormData()
          formulaire.append('fichier', fichier)
          return formulaire
        },
      })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
  })
}

/** POST /entreprise/scan-rib (E05, RG_01 : préremplit l'IBAN sans enregistrer). */
export function useScannerRib() {
  return useMutation<ResultatScanRib, EchecApi, File>({
    mutationFn: async (fichier) => {
      const { data, error, response } = await api.POST('/entreprise/scan-rib', {
        body: { fichier: fichier.name },
        bodySerializer: () => {
          const formulaire = new FormData()
          formulaire.append('fichier', fichier)
          return formulaire
        },
      })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
  })
}

// ---------------------------------------------------------------------------
// US-03 Équipe multi-utilisateurs (E06)
// ---------------------------------------------------------------------------

export type MembreEquipe = components['schemas']['MembreEquipeOut']
export type RoleEntreprise = MembreEquipe['role']

export const CLE_EQUIPE = ['equipe'] as const

export function useEquipe(actif = true) {
  return useQuery<MembreEquipe[]>({
    enabled: actif,
    queryKey: CLE_EQUIPE,
    queryFn: async () => {
      const { data, error } = await api.GET('/equipe')
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger la composition de l’équipe.'))
      return data
    },
  })
}

export function useInviterMembre() {
  const queryClient = useQueryClient()
  return useMutation<MembreEquipe, EchecApi, components['schemas']['InviterCollaborateurRequest']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/equipe/inviter', { body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: CLE_EQUIPE }),
  })
}

export function useChangerRoleMembre() {
  const queryClient = useQueryClient()
  return useMutation<MembreEquipe, EchecApi, { utilisateurId: string; role: RoleEntreprise }>({
    mutationFn: async ({ utilisateurId, role }) => {
      const { data, error, response } = await api.PATCH('/equipe/{utilisateur_id}/role', {
        params: { path: { utilisateur_id: utilisateurId } },
        body: { role },
      })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: CLE_EQUIPE }),
  })
}

export function useRevoquerMembre() {
  const queryClient = useQueryClient()
  return useMutation<void, EchecApi, string>({
    mutationFn: async (utilisateurId) => {
      const { error, response } = await api.DELETE('/equipe/{utilisateur_id}', {
        params: { path: { utilisateur_id: utilisateurId } },
      })
      if (!response.ok) throw { statut: response.status, erreur: error } satisfies EchecApi
    },
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: CLE_EQUIPE }),
  })
}

export function useAccepterInvitation() {
  return useMutation<components['schemas']['MessageResponse'], EchecApi, components['schemas']['AcceptInviteRequest']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/auth/accepter-invitation', { body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
  })
}

// ---------------------------------------------------------------------------
// US-37 Paramètres de relances automatiques entreprise
// ---------------------------------------------------------------------------

export type ParametresRelancesEntreprise = components['schemas']['RelancesConfigOut']

export function useRelancesEntreprise(actif = true) {
  return useQuery<ParametresRelancesEntreprise>({
    enabled: actif,
    queryKey: ['entreprise', 'relances'],
    queryFn: async () => {
      const { data, error } = await api.GET('/entreprise/relances')
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger les paramètres de relance.'))
      return data
    },
  })
}

export function useModifierRelancesEntreprise() {
  const queryClient = useQueryClient()
  return useMutation<ParametresRelancesEntreprise, EchecApi, components['schemas']['RelancesConfigUpdate']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.PATCH('/entreprise/relances', { body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: (donnees) => {
      queryClient.setQueryData(['entreprise', 'relances'], donnees)
    },
  })
}

// ---------------------------------------------------------------------------
// US-49 V2 Stripe Billing
// ---------------------------------------------------------------------------

export type AbonnementOut = components['schemas']['AbonnementDetailOut']
export type CheckoutUrlOut = components['schemas']['CheckoutUrlOut']
export type PortailUrlOut = components['schemas']['PortailUrlOut']

export const CLE_ABONNEMENT = ['abonnement'] as const

export function useAbonnement(actif = true) {
  return useQuery<AbonnementOut>({
    enabled: actif,
    queryKey: CLE_ABONNEMENT,
    queryFn: async () => {
      const { data, error } = await api.GET('/abonnement')
      if (!data) throw new Error(messageErreur(error, 'Impossible de charger l’état de l’abonnement.'))
      return data
    },
  })
}

export function useCheckoutStripe() {
  return useMutation<CheckoutUrlOut, EchecApi, void>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/abonnement/checkout')
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
  })
}

export function usePortailStripe() {
  return useMutation<PortailUrlOut, EchecApi, void>({
    mutationFn: async () => {
      const { data, error, response } = await api.POST('/abonnement/portail')
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
  })
}

export function useSimulerAbonnement() {
  const queryClient = useQueryClient()
  return useMutation<AbonnementOut, EchecApi, components['schemas']['SimulerAbonnementIn']>({
    mutationFn: async (corps) => {
      const { data, error, response } = await api.POST('/abonnement/simuler', { body: corps })
      if (!data) throw { statut: response.status, erreur: error } satisfies EchecApi
      return data
    },
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: CLE_ABONNEMENT })
      void queryClient.invalidateQueries({ queryKey: CLE_MOI })
    },
  })
}
