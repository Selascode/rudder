import { z } from 'zod'
import type { components } from '../api/schema'
import { CODES_TYPE, CODES_UNITE } from '../m3/catalogue'
import { formaterEuros, prixTexte } from '../montants'
import type { EtatRetour } from '../navigation'

export type Devis = components['schemas']['DevisDetail']
export type ResumeDevis = components['schemas']['DevisResume']
export type Ligne = components['schemas']['LigneOut']
export type Statut = ResumeDevis['statut']
export type TypeRemise = components['schemas']['RemiseIn']['type']
type CorpsLigne = components['schemas']['LigneCreate'] & components['schemas']['LigneUpdate']

/**
 * Règles d'affichage des devis (M5). Montants, quantités et taux restent du TEXTE de bout en
 * bout (RG_03, DEC-020) : le frontend met en forme les chaînes de l'API et ne calcule aucun
 * total ; HT, TVA et TTC viennent toujours du serveur.
 */

export const STATUTS = {
  BROUILLON: 'Brouillon',
  A_VALIDER: 'À valider',
  VALIDE: 'Validé',
  ENVOYE: 'Envoyé',
  ACCEPTE: 'Accepté',
  REFUSE: 'Refusé',
} as const satisfies Record<Statut, string>

type AvecStatut = Pick<ResumeDevis, 'statut' | 'archive_le'>

/** Statut affiché : « Archivé » prime (un devis archivé garde son dernier statut en base). */
export const libelleStatut = (d: AvecStatut): string => (d.archive_le ? 'Archivé' : STATUTS[d.statut])

/** Seuls les brouillons et devis « À valider » non archivés se modifient (RG_05). */
export const estModifiable = (d: AvecStatut): boolean => d.archive_le === null && (d.statut === 'BROUILLON' || d.statut === 'A_VALIDER')

/** « Salle de bain — Martin » : objet et client ; « Devis sans titre » si ni l'un ni l'autre. */
export const titreDevis = (d: Pick<ResumeDevis, 'objet' | 'client_nom'>): string => [d.objet, d.client_nom].filter(Boolean).join(' — ') || 'Devis sans titre'

/** Numéro définitif, attribué à la validation seulement (RG_04). */
export const numeroDevis = (d: Pick<ResumeDevis, 'numero'>): string => d.numero ?? 'N° attribué à la validation'

/** Date ISO → « 26/11/2026 » (heure de Paris). */
export const dateCourte = (iso: string): string => new Date(iso).toLocaleDateString('fr-FR', { timeZone: 'Europe/Paris' })

// ---------------------------------------------------------------------------
// Nombres en texte (aucune conversion en flottant)
// ---------------------------------------------------------------------------

/** « 20.00 » → « 20 », « 5.50 » → « 5.5 », « 2.75 » → « 2.75 » (zéros de fin retirés). */
export function sansZerosInutiles(texte: string): string {
  return texte.includes('.') ? texte.replace(/0+$/, '').replace(/\.$/, '') : texte
}

/** « 0.00 », « 0 » : montant nul (sans conversion en nombre). */
export const estNul = (texte: string): boolean => /^0+(\.0+)?$/.test(texte)

/** Taux proposés dans l'interface (DEC-030) ; l'API accepte tout taux de 0 à 100. */
export const TAUX_TVA = ['20', '10', '5.5', '0'] as const

/** « 5.50 » → « 5,5 % ». */
export const libelleTaux = (taux: string): string => `${sansZerosInutiles(taux).replace('.', ',')} %`

/** « 1.50 » → « 1,5 » (quantité affichée). */
export const quantiteAffichee = (quantite: string): string => sansZerosInutiles(quantite).replace('.', ',')

/** Quantité saisie (« 2,75 ») → texte de l'API (« 2.75 »), ou null : positive, 2 décimales au plus. */
export function quantiteTexte(saisie: string): string | null {
  const v = prixTexte(saisie)
  return v !== null && /[1-9]/.test(v) ? v : null
}

/**
 * Boutons − / + de la quantité : ±1 sur la partie entière, décimales gardées (« 2,5 » → « 3,5 »).
 * Calcul sur un entier de 8 chiffres au plus, donc exact ; null si le résultat sort des bornes.
 */
export function pasQuantite(saisie: string, sens: 1 | -1): string | null {
  const q = quantiteTexte(saisie)
  if (q === null) return sens === 1 ? '1' : null
  const [entier = '0', decimales] = q.split('.')
  const suivant = Number.parseInt(entier, 10) + sens
  if (suivant < 0) return null
  const texte = decimales ? `${suivant}.${decimales}` : String(suivant)
  return quantiteTexte(texte) === null ? null : texte.replace('.', ',')
}

/** Pourcentage de remise (« 12.5 ») : 100 au plus, comme l'API (RemiseIn). */
export function pourcentageValide(texte: string): boolean {
  const [brut = '', decimales = ''] = texte.split('.')
  const entier = brut.replace(/^0+(?=\d)/, '') // « 050 » vaut « 50 »
  return entier.length < 3 || (entier === '100' && /^0*$/.test(decimales))
}

/** Remise d'une ligne ou globale : « 10 % », « 50,00 € » ; « 0 % » sans remise. */
export function libelleRemise(remise: { type: string; valeur: string } | null): string {
  if (remise === null) return '0 %'
  return remise.type === 'POURCENTAGE' ? `${sansZerosInutiles(remise.valeur).replace('.', ',')} %` : formaterEuros(remise.valeur)
}

// ---------------------------------------------------------------------------
// Formulaire de ligne (E10 bis 3 à 5)
// ---------------------------------------------------------------------------

export type ChoixRemise = 'AUCUNE' | TypeRemise

export const schemaLigne = z
  .object({
    designation: z.string().trim().min(1, { error: 'Saisissez une désignation.' }).max(255, { error: '255 caractères maximum.' }),
    type_ligne: z.enum(CODES_TYPE, { error: 'Choisissez un type de ligne.' }),
    unite: z.enum(CODES_UNITE, { error: 'Choisissez une unité.' }),
    quantite: z.string().refine((v) => quantiteTexte(v) !== null, { error: 'Quantité positive, 2 décimales au plus (ex. 2,75).' }),
    // Vide = « À renseigner » (RG_02) : jamais de prix par défaut.
    prix: z.string().refine((v) => v.trim() === '' || prixTexte(v) !== null, { error: 'Prix invalide : ex. 45 ou 45,50 (2 décimales, positif).' }),
    taux: z.string().min(1, { error: 'Choisissez un taux de TVA.' }),
    remise: z.enum(['AUCUNE', 'POURCENTAGE', 'MONTANT']),
    remiseValeur: z.string(),
    enregistrerAuCatalogue: z.boolean(),
  })
  .superRefine((v, ctx) => {
    if (v.remise === 'AUCUNE') return
    const valeur = prixTexte(v.remiseValeur)
    if (valeur === null) ctx.addIssue({ code: 'custom', path: ['remiseValeur'], message: 'Remise invalide : ex. 10 ou 12,50 (2 décimales, positive).' })
    else if (v.remise === 'POURCENTAGE' && !pourcentageValide(valeur)) ctx.addIssue({ code: 'custom', path: ['remiseValeur'], message: 'Une remise en pourcentage ne dépasse pas 100 %.' })
  })
export type ValeursLigne = z.infer<typeof schemaLigne>

/** Remise envoyée à l'API (texte), ou null pour la retirer. */
export function corpsRemise(choix: ChoixRemise, valeur: string): { type: TypeRemise; valeur: string } | null {
  const texte = prixTexte(valeur)
  return choix === 'AUCUNE' || texte === null ? null : { type: choix, valeur: texte }
}

/** Corps de POST / PATCH d'une ligne : tout en texte, prix vide = null (« À renseigner »). */
export function corpsLigne(v: ValeursLigne): CorpsLigne {
  return {
    designation: v.designation.trim(),
    type_ligne: v.type_ligne,
    unite: v.unite,
    quantite: quantiteTexte(v.quantite) ?? v.quantite,
    prix_unitaire_ht: v.prix.trim() === '' ? null : prixTexte(v.prix),
    taux_tva: v.taux,
    remise: corpsRemise(v.remise, v.remiseValeur),
  }
}

// ---------------------------------------------------------------------------
// « Avant de valider » (E11) : chaque blocage de l'API mène à l'écran qui le lève
// ---------------------------------------------------------------------------

export interface CibleBlocage {
  vers: string
  action: string
  /** Retour au récapitulatif une fois la correction enregistrée. */
  etat?: EtatRetour
}

/**
 * Écran où corriger un blocage de validation (messages de `blocages_validation`, m5 service).
 * Rapprochement par début de message : un test couvre chaque message connu. Message inconnu
 * ou sans correction possible dans l'application (abonnement) : null, le texte suffit.
 */
export function cibleBlocage(message: string, devis: Pick<Devis, 'id' | 'client_id' | 'lignes'>): CibleBlocage | null {
  const etat = { retour: `/devis/${devis.id}/recapitulatif` }
  const ligne = (critere: (l: Ligne) => boolean): CibleBlocage | null => {
    const trouvee = devis.lignes.find(critere)
    return trouvee ? { vers: `/devis/${devis.id}/lignes/${trouvee.id}`, action: 'Corriger la ligne' } : null
  }
  if (message.startsWith('Complétez le profil')) return { vers: '/onboarding/entreprise', action: 'Compléter le profil' }
  if (message.startsWith('Client particulier') || message.startsWith('Client professionnel')) {
    return { vers: '/onboarding/paiement', action: 'Ajouter la mention', etat }
  }
  if (message.startsWith('Choisissez un client') || message.startsWith('Le client de ce devis est désactivé')) {
    return { vers: `/devis/${devis.id}/client`, action: 'Choisir le client' }
  }
  if (message.startsWith('Ajoutez l\'adresse de facturation')) {
    return devis.client_id ? { vers: `/clients/${devis.client_id}/modifier`, action: 'Compléter la fiche client', etat } : null
  }
  if (message.startsWith('Ajoutez au moins une ligne')) return { vers: `/devis/${devis.id}/catalogue`, action: 'Ajouter une ligne' }
  if (message.includes('« À renseigner »')) return ligne((l) => l.prix_a_renseigner)
  if (message.startsWith('TVA non applicable')) return ligne((l) => sansZerosInutiles(l.taux_tva) !== '0')
  return null
}
