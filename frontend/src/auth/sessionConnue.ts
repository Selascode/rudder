import { z } from 'zod'

/**
 * Dernière session ouverte sur ce téléphone (DEC-042) : de quoi rouvrir l'application sans
 * réseau pour dicter. Rien de secret : identifiants, prénom et autorisation de dicter. Le jeton
 * d'accès, lui, reste en mémoire seulement (DEC-005) ; sans lui, aucune donnée du serveur n'est
 * lisible. Effacée à la déconnexion.
 */
const CLE = 'rudder-session-connue'

const schema = z.object({
  utilisateur_id: z.string(),
  entreprise_id: z.string(),
  prenom: z.string().nullable(),
  /** Consentement à la dictée actif lors de la dernière lecture (US-42). */
  dictee: z.boolean(),
})
export type SessionConnue = z.infer<typeof schema>

const schemaJeton = z.object({ sub: z.string(), eid: z.string() })

/** Identité portée par le jeton d'accès (claims `sub` et `eid`), sans vérifier la signature :
 * sert à attribuer les dictées, jamais à autoriser quoi que ce soit (l'API vérifie). */
export function identiteDuJeton(jeton: string | null): Pick<SessionConnue, 'utilisateur_id' | 'entreprise_id'> | null {
  const charge = jeton?.split('.')[1]
  if (!charge) return null
  try {
    const json = atob(charge.replace(/-/g, '+').replace(/_/g, '/'))
    const resultat = schemaJeton.safeParse(JSON.parse(json))
    return resultat.success ? { utilisateur_id: resultat.data.sub, entreprise_id: resultat.data.eid } : null
  } catch {
    return null
  }
}

export function lireSessionConnue(): SessionConnue | null {
  try {
    const brut = localStorage.getItem(CLE)
    const resultat = brut ? schema.safeParse(JSON.parse(brut)) : null
    return resultat?.success ? resultat.data : null
  } catch {
    return null // stockage indisponible (navigation privée) ou contenu illisible
  }
}

function ecrire(session: SessionConnue): void {
  try {
    localStorage.setItem(CLE, JSON.stringify(session))
  } catch {
    // stockage indisponible : l'application ne s'ouvrira simplement pas hors ligne
  }
}

/** Nouveau jeton : retient l'utilisateur. Un autre compte repart de zéro (prénom, dictée). */
export function retenirIdentite(jeton: string): void {
  const identite = identiteDuJeton(jeton)
  if (!identite) return
  const connue = lireSessionConnue()
  if (connue?.utilisateur_id === identite.utilisateur_id) return ecrire({ ...connue, ...identite })
  ecrire({ ...identite, prenom: null, dictee: false })
}

/** Prénom ou autorisation de dicter relus du serveur, pour l'utilisateur déjà retenu. */
export function completerSessionConnue(complement: Partial<Pick<SessionConnue, 'prenom' | 'dictee'>>): void {
  const connue = lireSessionConnue()
  if (connue) ecrire({ ...connue, ...complement })
}

export function oublierSessionConnue(): void {
  try {
    localStorage.removeItem(CLE)
  } catch {
    // rien à effacer
  }
}
