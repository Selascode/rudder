import { z } from 'zod'
import type { components } from '../api/schema'
import { sansEspaces, siretValide } from '../m1/onboarding/validation'

export type Client = components['schemas']['ClientOut']
export type FicheClient = components['schemas']['ClientDetail']
export type Chantier = components['schemas']['ChantierOut']
export type DevisClient = components['schemas']['DevisClientOut']
export type PieceDossier = components['schemas']['PieceDossierOut']
export type TypeClient = components['schemas']['ClientCreate']['type_client']

export const TYPES_CLIENT = { PARTICULIER: 'Particulier', PRO: 'Professionnel' } as const satisfies Record<TypeClient, string>
const estTypeClient = (code: string): code is TypeClient => Object.hasOwn(TYPES_CLIENT, code)
export const libelleTypeClient = (code: string): string => (estTypeClient(code) ? TYPES_CLIENT[code] : code)
export const typeClientOuDefaut = (code: string): TypeClient => (estTypeClient(code) ? code : 'PARTICULIER')

/** Libellé du chantier créé à l'adresse du client (« Le chantier est à cette adresse », D5). */
export const LIBELLE_CHANTIER_ADRESSE_CLIENT = 'Adresse du client'

/** « DUPONT Jean » → « DJ » ; « Bâti-Rhône SARL » → « BS ». */
export function initiales(nom: string): string {
  const mots = nom.trim().split(/\s+/).filter(Boolean)
  return mots.slice(0, 2).map((m) => m[0]?.toUpperCase() ?? '').join('') || '?'
}

/** Lettre de regroupement de E18 (accents retirés, « # » hors alphabet). */
export function lettreDeGroupe(nom: string): string {
  const lettre = nom.trim().normalize('NFD').replace(/[\u0300-\u036f]/g, '')[0]?.toUpperCase() ?? ''
  return /[A-Z]/.test(lettre) ? lettre : '#'
}

const texte = (max: number) => z.string().trim().max(max, { error: `${max} caractères maximum.` })
const emailOuVide = texte(255).refine((v) => v === '' || z.email().safeParse(v).success, { error: 'Saisissez une adresse email valide.' })
const telephoneOuVide = texte(30).refine((v) => v === '' || /^[+0-9 ().-]{6,30}$/.test(v), { error: 'Numéro de téléphone invalide.' })

/**
 * Fiche client (E10 bis 1a, D4) : un seul champ de nom, « Nom et prénom » ou « Raison
 * sociale ». SIRET facultatif et réservé aux professionnels (ck_client_siret).
 */
export const schemaClient = z.object({
  type_client: z.enum(['PARTICULIER', 'PRO'], { error: 'Choisissez le type de client.' }),
  nom: texte(255).min(1, { error: 'Champ obligatoire.' }),
  siret: z.string().refine((v) => v.trim() === '' || siretValide(v), { error: 'SIRET invalide : 14 chiffres avec une clé de contrôle correcte.' }),
  email: emailOuVide,
  telephone: telephoneOuVide,
  adresse: z.string().trim(),
})
export type ValeursClient = z.infer<typeof schemaClient>

const vide = (v: string): string | null => (v.trim() === '' ? null : v.trim())

/** Coordonnées envoyées à l'API : champ vide = null (l'API refuse la chaîne vide). */
export const corpsCoordonnees = (v: ValeursClient) => ({
  type_client: v.type_client,
  nom_ou_raison_sociale: v.nom,
  siret: v.type_client === 'PRO' && v.siret.trim() ? sansEspaces(v.siret) : null,
  email: vide(v.email),
  telephone: vide(v.telephone),
  adresse_facturation: vide(v.adresse),
})

/** Création (E10 bis 1a) : coordonnées et, en option, le premier chantier (D5). */
export const schemaNouveauClient = schemaClient
  .extend({
    chantier_a_adresse_client: z.boolean(),
    chantier_libelle: texte(255),
    chantier_adresse: z.string().trim(),
  })
  .superRefine((v, ctx) => {
    if (v.chantier_a_adresse_client) return
    // Chantier ailleurs : facultatif, mais libellé et adresse vont ensemble.
    if (v.chantier_libelle && !v.chantier_adresse) ctx.addIssue({ code: 'custom', path: ['chantier_adresse'], message: 'Saisissez l’adresse du chantier.' })
    if (v.chantier_adresse && !v.chantier_libelle) ctx.addIssue({ code: 'custom', path: ['chantier_libelle'], message: 'Donnez un nom au chantier (ex. Salle de bain).' })
  })
export type ValeursNouveauClient = z.infer<typeof schemaNouveauClient>

export function corpsNouveauClient(v: ValeursNouveauClient) {
  const coordonnees = corpsCoordonnees(v)
  let chantier: { libelle: string; adresse_chantier: string } | null = null
  if (v.chantier_a_adresse_client && coordonnees.adresse_facturation) {
    chantier = { libelle: LIBELLE_CHANTIER_ADRESSE_CLIENT, adresse_chantier: coordonnees.adresse_facturation }
  } else if (!v.chantier_a_adresse_client && v.chantier_libelle && v.chantier_adresse) {
    chantier = { libelle: v.chantier_libelle, adresse_chantier: v.chantier_adresse }
  }
  return { ...coordonnees, chantier }
}

/** Chantier (ajout ou modification) : libellé et adresse obligatoires (ck_chantier_champs). */
export const schemaChantier = z.object({
  libelle: texte(255).min(1, { error: 'Donnez un nom au chantier (ex. Salle de bain).' }),
  adresse_chantier: z.string().trim().min(1, { error: 'Saisissez l’adresse du chantier.' }),
  notes_acces: z.string().trim(),
})
export type ValeursChantier = z.infer<typeof schemaChantier>
export const corpsChantier = (v: ValeursChantier) => ({ libelle: v.libelle, adresse_chantier: v.adresse_chantier, notes_acces: vide(v.notes_acces) })
