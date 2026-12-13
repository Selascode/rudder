import { useQueryClient } from '@tanstack/react-query'
import { type ReactNode, useEffect, useMemo, useState } from 'react'
import { api } from '../api/client'
import { viderCacheHorsLigne } from '../horsLigne/cacheLocal'
import { CLE_CONSENTEMENTS, CLE_MOI, type Consentement, consentementActif, type Moi } from '../m1/requetes'
import { viderCaptures } from '../m2/file'
import { ContexteSession, type Session, type StatutSession } from './contexte'
import { definirJeton, lireJeton, surChangementJeton } from './jeton'
import { causeDernierEchec, rafraichirSession } from './rafraichir'
import { completerSessionConnue, lireSessionConnue, oublierSessionConnue, retenirIdentite } from './sessionConnue'

/** Nouvel essai de reconnexion tant que l'application est ouverte hors ligne. */
export const RELANCE_HORS_LIGNE_MS = 30_000

/** Sans jeton : hors ligne si le serveur n'a pas pu répondre et qu'un compte est connu ici. */
const statutSansJeton = (): StatutSession => (causeDernierEchec() === 'reseau' && lireSessionConnue() ? 'hors-ligne' : 'deconnecte')

/** Restaure la session au démarrage (cookie de refresh) et suit l'état du jeton. */
export function FournisseurSession({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [statut, setStatut] = useState<StatutSession>(lireJeton() ? 'connecte' : 'initialisation')

  useEffect(() => {
    const desabonner = surChangementJeton((jeton) => {
      if (jeton) retenirIdentite(jeton)
      setStatut(jeton ? 'connecte' : statutSansJeton())
    })
    const jeton = lireJeton()
    if (jeton) retenirIdentite(jeton)
    else void rafraichirSession().then((nouveau) => setStatut(nouveau ? 'connecte' : statutSansJeton()))
    return desabonner
  }, [])

  // Hors ligne : nouvel essai au retour du réseau, et régulièrement (serveur revenu).
  useEffect(() => {
    if (statut !== 'hors-ligne') return
    const essayer = () => void rafraichirSession()
    window.addEventListener('online', essayer)
    const minuteur = window.setInterval(essayer, RELANCE_HORS_LIGNE_MS)
    return () => {
      window.removeEventListener('online', essayer)
      window.clearInterval(minuteur)
    }
  }, [statut])

  // Prénom et autorisation de dicter retenus pour une ouverture hors ligne (DEC-042), relus du
  // cache des requêtes : aucun appel en plus, et un retrait du consentement est pris en compte.
  useEffect(
    () =>
      queryClient.getQueryCache().subscribe((evenement) => {
        if (evenement.type !== 'updated' || evenement.query.state.status !== 'success') return
        const [cle] = evenement.query.queryKey as readonly unknown[]
        if (cle === CLE_MOI[0]) completerSessionConnue({ prenom: queryClient.getQueryData<Moi>(CLE_MOI)?.utilisateur.prenom ?? null })
        if (cle === CLE_CONSENTEMENTS[0]) {
          const liste = queryClient.getQueryData<Consentement[]>(CLE_CONSENTEMENTS)
          completerSessionConnue({ dictee: consentementActif(liste, 'TRAITEMENT_VOCAL_IA') !== undefined })
        }
      }),
    [queryClient],
  )

  const session = useMemo<Session>(
    () => ({
      statut,
      connecter: (jetonAcces) => definirJeton(jetonAcces),
      deconnecter: async () => {
        await api.POST('/auth/logout').catch(() => undefined)
        // Plus rien de ce compte sur le téléphone : ni session connue, ni dictées (DEC-040).
        oublierSessionConnue()
        definirJeton(null)
        queryClient.clear()
        await Promise.all([
          viderCaptures().catch(() => undefined),
          viderCacheHorsLigne().catch(() => undefined),
        ])
      },
    }),
    [statut, queryClient],
  )

  return <ContexteSession.Provider value={session}>{children}</ContexteSession.Provider>
}
