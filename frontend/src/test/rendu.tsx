import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { StrictMode } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { ContexteSession, type Session } from '../auth/contexte'
import { routes } from '../routes'

/** Monte l'application (routes réelles) sur `chemin`, avec une session simulée. */
export function rendreApplication(chemin: string, session: Partial<Session> = {}) {
  const fausseSession: Session = { statut: 'deconnecte', connecter: vi.fn(), deconnecter: vi.fn(), ...session }
  const routeur = createMemoryRouter(routes, { initialEntries: [chemin] })
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <ContexteSession.Provider value={fausseSession}>
          <RouterProvider router={routeur} />
        </ContexteSession.Provider>
      </QueryClientProvider>
    </StrictMode>,
  )
  return { routeur, session: fausseSession }
}

/** Réponse de openapi-fetch simulée. */
export const reponseApi = (statut: number, corps: unknown) => ({
  data: statut < 300 ? corps : undefined,
  error: statut >= 300 ? corps : undefined,
  response: new Response(null, { status: statut }),
})

/** Réponses GET par chemin (ex. { '/me': …, '/consentements': [] }) ; chemin inconnu : 404. */
export const getParChemin = (reponses: Record<string, unknown>) => (chemin: string) =>
  Promise.resolve(chemin in reponses ? reponseApi(200, reponses[chemin]) : reponseApi(404, { detail: 'Introuvable' }))

/** Jeton d'accès de test : seuls les claims `sub` et `eid` sont lus côté client (DEC-042). */
export const jetonDeTest = (utilisateur = 'utilisateur-1', entreprise = 'entreprise-1') =>
  `entete.${btoa(JSON.stringify({ sub: utilisateur, eid: entreprise })).replace(/=+$/, '')}.signature`

/** CGU et politique acceptées (US-42) : sans elles, tout écran protégé renvoie vers /conditions. */
export const conditionsSignees = ['CGU', 'POLITIQUE_CONFIDENTIALITE'].map((type) => ({
  id: `${type}-signe`,
  type_consentement: type,
  version_document: '2026-11',
  accepte_le: '2026-11-26T09:00:00Z',
  revoque_le: null,
}))
