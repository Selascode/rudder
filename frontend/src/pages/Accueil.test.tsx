import { screen, within } from '@testing-library/react'
import userEvent from '@testing-library/user-event'
import { beforeEach, describe, expect, it, vi } from 'vitest'
import { api } from '../api/client'
import { conditionsSignees, getParChemin, rendreApplication } from '../test/rendu'

vi.mock('../api/client', () => ({ api: { POST: vi.fn(), GET: vi.fn(), PATCH: vi.fn() } }))
const GET = vi.mocked(api.GET)

const connecte = { statut: 'connecte' as const }
const moi = (statut_abonnement = 'ACTIF') => ({
  utilisateur: { prenom: 'Camille' },
  entreprise: { nom_commercial: 'Studio Lemoine', profil_complet: true, statut_abonnement },
})
const compteurs = {
  a_valider: 3,
  prix_a_renseigner: 4,
  devis_prix_a_renseigner: 2,
  dernier_sans_prix: { id: 'd9', client_nom: 'MARTIN Paul', objet: 'Salle de bain', sans_prix: 2 },
  chiffre_du_mois_ttc: '12480.00',
  devis_du_mois: 5,
  dossiers_en_cours: 4,
  devis_acceptes: 3,
  devis_refuses: 1,
  taux_acceptation: '75.0',
}
const aucunCompteur = {
  a_valider: 0,
  prix_a_renseigner: 0,
  devis_prix_a_renseigner: 0,
  dernier_sans_prix: null,
  chiffre_du_mois_ttc: '0.00',
  devis_du_mois: 0,
  dossiers_en_cours: 0,
  devis_acceptes: 0,
  devis_refuses: 0,
  taux_acceptation: null,
}

function simulerApi({
  abonnement = 'ACTIF',
  devis = compteurs,
  clients = 48,
  interventions = 2,
}: { abonnement?: string; devis?: unknown; clients?: number; interventions?: number } = {}) {
  GET.mockImplementation(getParChemin({
    '/me': moi(abonnement),
    '/consentements': conditionsSignees,
    '/devis/compteurs': devis,
    '/clients/compteur': { clients },
    '/interventions/compteur-jour': { aujourd_hui: interventions },
  }) as never)
}

beforeEach(() => {
  GET.mockReset()
})

describe('E07 — Accueil et tableau de bord', () => {
  it('affiche les chiffres réels de l’API : entreprise, abonnement, clients, devis à valider, prix à renseigner', async () => {
    simulerApi()
    rendreApplication('/accueil', connecte)
    expect(await screen.findByRole('heading', { name: 'Bonjour Camille' })).toBeInTheDocument()
    expect(await screen.findByText('Studio Lemoine')).toBeInTheDocument()
    expect(screen.getByText('Abonnement actif')).toBeInTheDocument()

    const clients = await screen.findByRole('link', { name: /Clients.*48 contacts/ })
    expect(clients).toHaveAttribute('href', '/clients')
    const devis = screen.getByRole('link', { name: /^Devis.*3 à valider/ })
    expect(devis).toHaveAttribute('href', '/devis')

    const mois = screen.getByRole('link', { name: /Devis ce mois-ci.*12\s*480,00\s*€/ })
    expect(mois).toHaveAttribute('href', '/devis')
    const dossiers = screen.getByRole('link', { name: /Dossiers en cours.*4/ })
    expect(dossiers).toHaveAttribute('href', '/devis')
    const planning = screen.getByRole('link', { name: /Planning.*2 interventions aujourd’hui/ })
    expect(planning).toHaveAttribute('href', '/planning')
    const compte = screen.getByRole('link', { name: /Mon compte/ })
    expect(compte).toHaveAttribute('href', '/mon-compte')

    // RG_02 : le bandeau mène au plus récent des devis concernés et annonce les autres.
    const bandeau = screen.getByRole('link', { name: /4 prix à renseigner/ })
    expect(bandeau).toHaveAttribute('href', '/devis/d9')
    expect(within(bandeau).getByText('Devis MARTIN Paul · Salle de bain et 1 autre devis')).toBeInTheDocument()
  })

  it('n’a plus aucun élément « Bientôt » sur l’accueil', async () => {
    simulerApi({ interventions: 0 })
    rendreApplication('/accueil', connecte)
    await screen.findByRole('link', { name: /48 contacts/ })
    expect(screen.getByRole('link', { name: /Planning.*Aucune intervention aujourd’hui/ })).toBeInTheDocument()
    expect(screen.queryByText('Bientôt')).not.toBeInTheDocument()
  })

  it('sans devis à valider ni prix manquant : pas de badge, pas de bandeau', async () => {
    simulerApi({ devis: aucunCompteur, clients: 1 })
    rendreApplication('/accueil', connecte)
    expect(await screen.findByRole('link', { name: /Clients.*1 contact$/ })).toBeInTheDocument()
    expect(screen.getByRole('link', { name: /^Devis.*Rien à valider/ })).toBeInTheDocument()
    expect(screen.queryByText(/prix à renseigner/)).not.toBeInTheDocument()
  })

  it('signale un abonnement suspendu', async () => {
    simulerApi({ abonnement: 'SUSPENDU' })
    rendreApplication('/accueil', connecte)
    expect(await screen.findByText('Abonnement suspendu')).toBeInTheDocument()
    expect(screen.queryByText('Abonnement actif')).not.toBeInTheDocument()
  })

  it('affiche le logo de l’entreprise sur le tableau de bord quand il est enregistré', async () => {
    GET.mockImplementation(
      getParChemin({
        '/me': {
          utilisateur: { prenom: 'Camille' },
          entreprise: {
            nom_commercial: 'Studio Lemoine',
            profil_complet: true,
            statut_abonnement: 'ACTIF',
            logo_url: 'medias/e1/logo/logo.png',
          },
        },
        '/entreprise/logo': new Blob([new Uint8Array([137, 80, 78, 71])], { type: 'image/png' }),
        '/consentements': conditionsSignees,
        '/devis/compteurs': aucunCompteur,
        '/clients/compteur': { clients: 0 },
        '/interventions/compteur-jour': { aujourd_hui: 0 },
      }) as never,
    )
    rendreApplication('/accueil', connecte)
    const logo = await screen.findByRole('img', { name: 'Logo Studio Lemoine' })
    expect(logo).toHaveAttribute('src', expect.stringMatching(/^data:image\/png;base64,/))
  })

  it('le menu s’ouvre en fenêtre flottante sur fond flouté et mène aux écrans sans raccourci', async () => {
    simulerApi()
    const { routeur } = rendreApplication('/accueil', connecte)
    const bouton = await screen.findByRole('button', { name: 'Menu' })
    expect(bouton).toHaveAttribute('aria-expanded', 'false')
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()

    await userEvent.click(bouton)
    expect(bouton).toHaveAttribute('aria-expanded', 'true')
    const fenetre = screen.getByRole('dialog', { name: 'Menu' })
    expect(fenetre).toHaveAttribute('aria-modal', 'true')
    expect(screen.getByTestId('fond-fenetre')).toHaveClass('backdrop-blur-md')
    // Le focus entre dans la fenêtre et n'en sort pas (tabulation circulaire).
    expect(within(fenetre).getByRole('button', { name: 'Fermer le menu' })).toHaveFocus()
    await userEvent.tab({ shift: true })
    expect(within(fenetre).getByRole('button', { name: 'Se déconnecter' })).toHaveFocus()
    await userEvent.tab()
    expect(within(fenetre).getByRole('button', { name: 'Fermer le menu' })).toHaveFocus()

    const menu = within(fenetre).getByRole('navigation', { name: 'Menu' })
    expect(within(menu).getByRole('link', { name: /Mes dictées/ })).toHaveAttribute('href', '/devis/dictees')
    expect(within(menu).getByRole('link', { name: /Profil de l’entreprise/ })).toHaveAttribute('href', '/onboarding/entreprise')
    expect(within(menu).getByRole('link', { name: /Confidentialité et données/ })).toHaveAttribute('href', '/confidentialite')
    expect(document.body.style.overflow).toBe('hidden')

    await userEvent.click(within(menu).getByRole('link', { name: /Catalogue de prix/ }))
    expect(routeur.state.location.pathname).toBe('/catalogue')
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
    expect(document.body.style.overflow).toBe('')
  })

  it('le menu se ferme par « ✕ », par Échap et par un clic sur le fond, et rend le focus au bouton', async () => {
    simulerApi()
    rendreApplication('/accueil', connecte)
    const bouton = await screen.findByRole('button', { name: 'Menu' })

    await userEvent.click(bouton)
    await userEvent.click(screen.getByRole('button', { name: 'Fermer le menu' }))
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
    expect(bouton).toHaveFocus()
    expect(bouton).toHaveAttribute('aria-expanded', 'false')

    await userEvent.click(bouton)
    await userEvent.keyboard('{Escape}')
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()

    await userEvent.click(bouton)
    await userEvent.click(screen.getByTestId('fond-fenetre'))
    expect(screen.queryByRole('dialog', { name: 'Menu' })).not.toBeInTheDocument()
  })
})
