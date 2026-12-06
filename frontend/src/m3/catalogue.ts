import { z } from 'zod'
import type { components } from '../api/schema'
import { prixTexte } from '../montants'

export type Prestation = components['schemas']['PrestationOut']
export type TypeLigne = components['schemas']['PrestationCreate']['type_ligne']
export type Unite = components['schemas']['PrestationCreate']['unite']
export type Metier = NonNullable<components['schemas']['PrestationOut']['metier']>
export type MetierCatalogue = components['schemas']['CatalogueMetierResume']['code']
export type CatalogueMetierResume = components['schemas']['CatalogueMetierResume']
export type ResultatCatalogueMetier = components['schemas']['ResultatCatalogueMetier']

/**
 * Libellés d'affichage (D7) : l'API garde les codes du MPD (ck_cat_type, ck_cat_unite,
 * ck_cat_metier), l'interface les traduit. `satisfies` garantit qu'aucun code n'est oublié.
 */
export const TYPES_LIGNE = {
  MAIN_OEUVRE: 'Main-d’œuvre',
  FOURNITURE: 'Fourniture',
  FORFAIT: 'Forfait',
} as const satisfies Record<TypeLigne, string>

export const UNITES = {
  HEURE: { court: 'h', long: 'Heure (h)' },
  JOUR: { court: 'jour', long: 'Jour' },
  UNITE: { court: 'u', long: 'Unité (u)' },
  FORFAIT: { court: 'forfait', long: 'Forfait' },
  LOT: { court: 'lot', long: 'Lot' },
  M: { court: 'm', long: 'Mètre (m)' },
  ML: { court: 'ml', long: 'Mètre linéaire (ml)' },
  M2: { court: 'm²', long: 'Mètre carré (m²)' },
  M3: { court: 'm³', long: 'Mètre cube (m³)' },
  KG: { court: 'kg', long: 'Kilogramme (kg)' },
} as const satisfies Record<Unite, { court: string; long: string }>

export const METIERS = {
  PLOMBERIE: 'Plomberie / Chauffage',
  ELECTRICITE: 'Électricité',
  PEINTURE: 'Peinture / Revêtements',
  MACONNERIE: 'Maçonnerie / Gros œuvre',
  CARRELAGE: 'Carrelage / Faïence',
  MENUISERIE: 'Menuiserie',
  PLATRERIE: 'Plâtrerie / Isolation',
  AUTRE: 'Autre',
} as const satisfies Record<Metier, string>

/** Codes dans l'ordre d'affichage ; un test vérifie qu'ils couvrent exactement les libellés. */
export const CODES_TYPE = ['MAIN_OEUVRE', 'FOURNITURE', 'FORFAIT'] as const satisfies readonly TypeLigne[]
export const CODES_UNITE = ['HEURE', 'JOUR', 'UNITE', 'FORFAIT', 'LOT', 'M', 'ML', 'M2', 'M3', 'KG'] as const satisfies readonly Unite[]
export const CODES_METIER = [
  'PLOMBERIE',
  'ELECTRICITE',
  'PEINTURE',
  'MACONNERIE',
  'CARRELAGE',
  'MENUISERIE',
  'PLATRERIE',
  'AUTRE',
] as const satisfies readonly Metier[]

export const MAX_ALIAS = 20

/**
 * Formulaire de prestation (US-24, US-25, US-26, US-27). Le prix reste du TEXTE (RG_03) :
 * vide = « à renseigner » (RG_02, aucun prix par défaut), sinon « 45 », « 45,5 » ou « 1 900,00 ».
 */
export const schemaPrestation = z.object({
  designation: z.string().trim().min(1, { error: 'Saisissez une désignation.' }).max(255, { error: '255 caractères maximum.' }),
  type_ligne: z.enum(CODES_TYPE, { error: 'Choisissez un type de ligne.' }),
  unite: z.enum(CODES_UNITE, { error: 'Choisissez une unité.' }),
  prix: z.string().refine((v) => v.trim() === '' || prixTexte(v) !== null, { error: 'Prix invalide : ex. 45 ou 45,50 (2 décimales, positif).' }),
  metier: z.string(),
  alias: z.array(z.string().trim().min(1).max(100)).max(MAX_ALIAS, { error: `Au plus ${MAX_ALIAS} alias par prestation.` }),
})
export type ValeursPrestation = z.infer<typeof schemaPrestation>

/** Corps de POST / PATCH /prestations : prix en texte normalisé, ou null (« à renseigner »). */
export const corpsPrestation = (v: ValeursPrestation) => ({
  designation: v.designation,
  type_ligne: v.type_ligne,
  unite: v.unite,
  prix_unitaire_ht: v.prix.trim() === '' ? null : prixTexte(v.prix),
  metier: metierOuRien(v.metier) ?? null,
  alias: v.alias,
})

// L'API renvoie `type_ligne`, `unite` et `metier` en texte : gardes de type plutôt qu'assertions.
const estTypeLigne = (code: string): code is TypeLigne => Object.hasOwn(TYPES_LIGNE, code)
const estUnite = (code: string): code is Unite => Object.hasOwn(UNITES, code)
const estMetier = (code: string): code is Metier => Object.hasOwn(METIERS, code)

/** « M2 » → « m² » (code inconnu : affiché tel quel). */
export const uniteCourte = (code: string): string => (estUnite(code) ? UNITES[code].court : code)
/** « MAIN_OEUVRE » → « Main-d'œuvre ». */
export const libelleType = (code: string): string => (estTypeLigne(code) ? TYPES_LIGNE[code] : code)
/** « PLOMBERIE » → « Plomberie / Chauffage ». */
export const libelleMetier = (code: string): string => (estMetier(code) ? METIERS[code] : code)
/** Valeur de formulaire pour une prestation lue : undefined si le code est inconnu. */
export const typeOuRien = (code: string): TypeLigne | undefined => (estTypeLigne(code) ? code : undefined)
export const uniteOuRien = (code: string): Unite | undefined => (estUnite(code) ? code : undefined)
export const metierOuRien = (code: string | null | undefined): Metier | undefined => (code && estMetier(code) ? code : undefined)
