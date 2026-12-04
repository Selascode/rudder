import { QueryClient, QueryClientProvider } from '@tanstack/react-query'
import { render } from '@testing-library/react'
import { StrictMode } from 'react'
import { createMemoryRouter, RouterProvider } from 'react-router'
import { vi } from 'vitest'
import { routesBackoffice } from '../routes'
import { ContexteEquipe, type SessionEquipe } from '../session'

export const LEA = { id: 'membre-1', nom_affiche: 'Léa M.' }

/** Monte le back-office (routes réelles) sur `chemin`, avec une session d'équipe simulée. */
export function rendreBackoffice(chemin: string, session: Partial<SessionEquipe> = {}) {
  const fausseSession: SessionEquipe = { membre: LEA, expiree: false, connecter: vi.fn(), deconnecter: vi.fn(), ...session }
  const routeur = createMemoryRouter(routesBackoffice, { initialEntries: [chemin] })
  const queryClient = new QueryClient({ defaultOptions: { queries: { retry: false }, mutations: { retry: false } } })
  render(
    <StrictMode>
      <QueryClientProvider client={queryClient}>
        <ContexteEquipe.Provider value={fausseSession}>
          <RouterProvider router={routeur} />
        </ContexteEquipe.Provider>
      </QueryClientProvider>
    </StrictMode>,
  )
  return { routeur, session: fausseSession }
}

/** Ligne de B01 (PiloteResume) ; `n` distingue les pilotes. */
export const pilote = (n: number, extra: Record<string, unknown> = {}) => ({
  entreprise_id: `ent-${n}`,
  nom_commercial: `Entreprise ${n}`,
  siret: '81234567800019',
  statut_abonnement: 'ACTIF',
  profil_complet: true,
  cree_le: '2026-09-02T08:00:00Z',
  cloture_le: null,
  contact_prenom: 'Marc',
  contact_nom: 'Bernard',
  contact_email: `pilote${n}@exemple.fr`,
  en_attente_activation: false,
  devis_30j: n,
  derniere_activite: null,
  ...extra,
})

export const detail = (n: number, extra: Record<string, unknown> = {}) => ({
  ...pilote(n),
  nb_prestations: 12,
  dernier_changement_abonnement: null,
  ...extra,
})

export const metriquesPilote = (n: number, extra: Record<string, unknown> = {}) => ({
  entreprise_id: `ent-${n}`,
  nom_commercial: `Entreprise ${n}`,
  statut_abonnement: 'ACTIF',
  dictees_vocales: 7,
  dictees_ecrites: 2,
  dictees_en_erreur: 1,
  taux_erreur_ia: '0.11',
  devis_crees: 5,
  devis_valides: 4,
  devis_envoyes: 3,
  devis_acceptes: 2,
  devis_refuses: 1,
  corrections_par_devis_envoye: '0.67',
  delai_median_dictee_envoi_minutes: '90.50',
  derniere_activite: '2026-11-28T09:42:00Z',
  ...extra,
})
