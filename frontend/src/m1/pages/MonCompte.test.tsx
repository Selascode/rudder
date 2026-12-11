import { screen } from '@testing-library/react'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../../api/client'
import { conditionsSignees, getParChemin, rendreApplication } from '../../test/rendu'

vi.mock('../../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const GET = vi.mocked(api.GET)

const connecte = { statut: 'connecte' as const }

beforeEach(() => {
  GET.mockReset()
})

describe('E21 — Mon compte', () => {
  it('affiche l’abonnement, les statistiques réelles d’activité et les tarifs appliqués', async () => {
    GET.mockImplementation(
      getParChemin({
        '/me': {
          utilisateur: { prenom: 'Camille', nom: 'Lemoine', email: 'camille@lemoine.fr' },
          entreprise: {
            nom_commercial: 'Studio Lemoine',
            profil_complet: true,
            statut_abonnement: 'ACTIF',
            regime_tva: 'ASSUJETTI',
            taux_tva_defaut: '20.00',
            conditions_paiement_defaut: 'Paiement à 30 jours',
          },
        },
        '/consentements': conditionsSignees,
        '/devis/compteurs': {
          a_valider: 2,
          prix_a_renseigner: 0,
          devis_prix_a_renseigner: 0,
          dernier_sans_prix: null,
          chiffre_du_mois_ttc: '4500.00',
          devis_du_mois: 3,
          dossiers_en_cours: 6,
          devis_acceptes: 3,
          devis_refuses: 1,
          taux_acceptation: '75.0',
        },
        '/clients/compteur': { clients: 12 },
        '/prestations': [{ id: 'p1' }, { id: 'p2' }],
      }) as never,
    )

    rendreApplication('/mon-compte', connecte)
    expect(await screen.findByRole('heading', { name: 'Mon compte' })).toBeInTheDocument()
    expect(await screen.findByText('Studio Lemoine')).toBeInTheDocument()
    expect(screen.getByText('Actif')).toBeInTheDocument()
    expect(await screen.findByText(/4\s*500,00\s*€/)).toBeInTheDocument()
    expect(screen.getByText('75,0 %')).toBeInTheDocument()
    expect(screen.getByText('Assujetti (20 %)')).toBeInTheDocument()
    expect(screen.getByText('Paiement à 30 jours')).toBeInTheDocument()
    expect(screen.getByText('2 prestations au catalogue')).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /Profil de l’entreprise/ })).toHaveAttribute('href', '/onboarding/entreprise')
    expect(screen.getByRole('link', { name: /Catalogue de prix/ })).toHaveAttribute('href', '/catalogue')
    expect(screen.getByRole('link', { name: /Confidentialité et données/ })).toHaveAttribute('href', '/confidentialite')
  })
})
