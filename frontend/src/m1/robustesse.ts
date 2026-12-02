/**
 * Robustesse d'un mot de passe, estimée **dans le navigateur** par zxcvbn-ts (DEC-015) :
 * le mot de passe n'est jamais envoyé pour cette estimation. Bibliothèque et dictionnaires
 * (commun + français) sont chargés à la première évaluation, hors du bundle initial.
 *
 * Indicatif uniquement : seule la règle du backend (10 à 128 caractères) bloque la saisie.
 */
export type Niveau = 'faible' | 'moyen' | 'bon' | 'excellent'

export interface Evaluation {
  niveau: Niveau
  libelle: string
  conseil: string | null
}

type Verificateur = (motDePasse: string, motsDuContexte: string[]) => number

let chargement: Promise<Verificateur> | null = null

function chargerVerificateur(): Promise<Verificateur> {
  chargement ??= Promise.all([
    import('@zxcvbn-ts/core'),
    import('@zxcvbn-ts/language-common'),
    import('@zxcvbn-ts/language-fr'),
  ]).then(([{ ZxcvbnFactory }, commun, francais]) => {
    const zxcvbn = new ZxcvbnFactory({
      translations: francais.translations,
      graphs: commun.adjacencyGraphs,
      dictionary: { ...commun.dictionary, ...francais.dictionary },
    })
    return (motDePasse, motsDuContexte) => zxcvbn.check(motDePasse, motsDuContexte).score
  })
  return chargement
}

const PAR_SCORE: Evaluation[] = [
  { niveau: 'faible', libelle: 'Faible', conseil: 'Allongez-le ou évitez les mots courants.' },
  { niveau: 'faible', libelle: 'Faible', conseil: 'Allongez-le ou évitez les mots courants.' },
  { niveau: 'moyen', libelle: 'Moyen', conseil: 'Ajoutez quelques mots pour le renforcer.' },
  { niveau: 'bon', libelle: 'Bon', conseil: null },
  { niveau: 'excellent', libelle: 'Excellent', conseil: null },
]

/**
 * Score zxcvbn (0 à 4) ramené à 4 niveaux. `motsDuContexte` (prénom, nom, email) sont
 * traités comme des mots devinables pour ce seul calcul.
 */
export async function evaluerMotDePasse(motDePasse: string, motsDuContexte: string[] = []): Promise<Evaluation> {
  const verifier = await chargerVerificateur()
  const score = Math.max(0, Math.min(4, verifier(motDePasse, motsDuContexte.filter(Boolean))))
  return PAR_SCORE[score] ?? PAR_SCORE[0]!
}
