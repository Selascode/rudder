import { z } from 'zod'

/** Règles alignées sur le backend m1_auth (constants.py : mot de passe de 10 à 128 caractères). */
export const MOT_DE_PASSE_MIN = 10
export const MOT_DE_PASSE_MAX = 128

const email = z.email({ error: 'Saisissez une adresse email valide.' })
const motDePasse = z
  .string()
  .min(MOT_DE_PASSE_MIN, { error: `${MOT_DE_PASSE_MIN} caractères minimum.` })
  .max(MOT_DE_PASSE_MAX, { error: `${MOT_DE_PASSE_MAX} caractères maximum.` })
const nomOptionnel = z.string().trim().max(100, { error: '100 caractères maximum.' })

export const schemaConnexion = z.object({
  email,
  password: z.string().min(1, { error: 'Saisissez votre mot de passe.' }),
})

export const schemaInscription = z.object({
  prenom: nomOptionnel,
  nom: nomOptionnel,
  email,
  password: motDePasse,
  // Une seule case dans la maquette (E02) : elle vaut acceptation des CGU ET de la politique.
  accepte: z.literal(true, { error: 'Acceptez les conditions pour créer votre compte.' }),
})

export const schemaEmail = z.object({ email })

export type Connexion = z.infer<typeof schemaConnexion>
export type Inscription = z.infer<typeof schemaInscription>
export type FormulaireEmail = z.infer<typeof schemaEmail>

export const schemaNouveauMotDePasse = z
  .object({ nouveau: motDePasse, confirmation: z.string() })
  .refine((v) => v.nouveau === v.confirmation, { path: ['confirmation'], error: 'Les deux mots de passe ne correspondent pas.' })

export type NouveauMotDePasse = z.infer<typeof schemaNouveauMotDePasse>
